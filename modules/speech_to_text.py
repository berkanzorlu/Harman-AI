"""Streaming speech-to-text utilities powered by OpenAI Whisper."""

from __future__ import annotations

import logging
import os
import queue
import threading
import time
from typing import Optional, Tuple

try:  # pragma: no cover - optional dependency
    import numpy as np
except ImportError:  # pragma: no cover - optional dependency
    np = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import sounddevice as sd
except ImportError:  # pragma: no cover - optional dependency
    sd = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import whisper as openai_whisper
    _WHISPER_IMPORT_ERROR: Optional[BaseException] = None
except Exception as exc:  # pragma: no cover - optional dependency
    openai_whisper = None  # type: ignore
    _WHISPER_IMPORT_ERROR = exc

try:  # pragma: no cover - optional dependency
    import torch
except Exception:  # pragma: no cover - optional dependency
    torch = None  # type: ignore

LOGGER = logging.getLogger(__name__)

SAMPLERATE = 16_000
CHANNELS = 1
DEFAULT_SILENCE_THRESHOLD = 0.01
DEFAULT_SILENCE_DURATION = 1.5
DEFAULT_MODEL_ENV = "WHISPER_MODEL_ID"
DEFAULT_MODEL_ID = "tiny"

_MODEL_LOCK = threading.Lock()
_WHISPER_MODEL: Optional[Tuple[str, str, object]] = None


class SpeechToTextError(RuntimeError):
    """Raised when the streaming recogniser cannot operate."""


def _resolve_model_id() -> str:
    """Return the configured Whisper model identifier."""

    env_model = os.environ.get(DEFAULT_MODEL_ENV, "").strip()
    if not env_model:
        env_model = os.environ.get("OPENAI_WHISPER_MODEL", "").strip()
    return env_model or DEFAULT_MODEL_ID


def _load_whisper_model() -> Tuple[str, str, object]:
    """Load (or reuse) the Whisper model with sensible fallbacks."""

    if openai_whisper is None:  # pragma: no cover - optional dependency
        detail = ""
        if '_WHISPER_IMPORT_ERROR' in globals() and _WHISPER_IMPORT_ERROR is not None:
            detail = f" ({_WHISPER_IMPORT_ERROR})"
        raise SpeechToTextError(
            "openai-whisper kütüphanesi eksik veya yüklenemedi. `pip install openai-whisper` komutunu çalıştırın"
            f" ve ffmpeg kurulumunu doğrulayın.{detail}"
        )

    model_id = _resolve_model_id()
    device = "cuda" if torch is not None and torch.cuda.is_available() else "cpu"

    global _WHISPER_MODEL
    with _MODEL_LOCK:
        if _WHISPER_MODEL is not None:
            cached_model_id, cached_device, cached_model = _WHISPER_MODEL
            if cached_model_id == model_id and cached_device == device:
                return _WHISPER_MODEL

        LOGGER.info("🔎 Yükleniyor: Whisper modeli %s (%s)", model_id, device.upper())

        try:
            model = openai_whisper.load_model(model_id, device=device)
        except Exception as exc:
            if device == "cuda":
                LOGGER.warning(
                    "Whisper modeli GPU üzerinde başlatılamadı (%s). CPU moduna geçiliyor.",
                    exc,
                )
                device = "cpu"
                try:
                    model = openai_whisper.load_model(model_id, device=device)
                except Exception as cpu_exc:  # pragma: no cover - runtime guard
                    raise SpeechToTextError(
                        "Whisper modeli yüklenemedi: %s. openai-whisper ve ffmpeg kurulumunu kontrol edin." % cpu_exc
                    ) from cpu_exc
            else:
                raise SpeechToTextError(
                    "Whisper modeli yüklenemedi: %s. openai-whisper ve ffmpeg kurulumunu kontrol edin." % exc
                ) from exc

        _WHISPER_MODEL = (model_id, device, model)
        return _WHISPER_MODEL


def _rms(samples: "np.ndarray") -> float:
    return float(np.sqrt(np.mean(np.square(samples), dtype=float)))


def listen_until_silence(
    *,
    threshold: float = DEFAULT_SILENCE_THRESHOLD,
    silence_duration: float = DEFAULT_SILENCE_DURATION,
    samplerate: int = SAMPLERATE,
    channels: int = CHANNELS,
    timeout: Optional[float] = None,
    max_duration: Optional[float] = None,
) -> "np.ndarray":
    """Capture microphone audio until silence is detected."""

    if sd is None:  # pragma: no cover - optional dependency
        raise SpeechToTextError(
            "sounddevice kütüphanesi eksik. `pip install sounddevice` komutunu çalıştırın."
        )
    if np is None:  # pragma: no cover - optional dependency
        raise SpeechToTextError("numpy kütüphanesi eksik. `pip install numpy` komutunu çalıştırın.")

    buffer: list["np.ndarray"] = []
    audio_queue: "queue.Queue[np.ndarray]" = queue.Queue()
    recording = True
    silent_time = 0.0
    heard_audio = False
    frame_length = max(1, int(samplerate * 0.02))
    start_time = time.monotonic()

    def _callback(indata, frames, time_info, status):  # type: ignore[override]
        nonlocal recording
        if status:
            LOGGER.debug("InputStream status: %s", status)
        if not recording:
            raise sd.CallbackStop()  # pragma: no cover - stream shutdown
        audio_queue.put(indata.copy())

    LOGGER.info("🎤 Dinleniyor... (sessizlik algılanınca duracak)")

    with sd.InputStream(
        callback=_callback,
        channels=channels,
        samplerate=samplerate,
        blocksize=frame_length,
        dtype="float32",
    ):
        while True:
            try:
                chunk = audio_queue.get(timeout=timeout or 0.1)
            except queue.Empty:
                if max_duration is not None and (time.monotonic() - start_time) > max_duration:
                    LOGGER.debug("Maksimum dinleme süresi aşıldı (%.2fs)", max_duration)
                    recording = False
                    break
                continue

            if chunk.size == 0:
                continue

            samples = chunk.reshape(-1)
            buffer.append(samples)

            rms = _rms(samples)
            if rms >= threshold:
                heard_audio = True
                silent_time = 0.0
            else:
                silent_time += len(samples) / samplerate
                if heard_audio and silent_time >= silence_duration:
                    LOGGER.debug("Sessizlik eşiği aşıldı: %.2fs", silent_time)
                    recording = False
                    break

            if max_duration is not None and (time.monotonic() - start_time) > max_duration:
                LOGGER.debug("Maksimum dinleme süresi aşıldı (%.2fs)", max_duration)
                recording = False
                break

    recording = False

    if not buffer:
        return np.array([], dtype=np.float32)

    audio = np.concatenate(buffer).astype(np.float32)
    return audio


def transcribe_audio(
    *,
    threshold: float = DEFAULT_SILENCE_THRESHOLD,
    silence_duration: float = DEFAULT_SILENCE_DURATION,
    samplerate: int = SAMPLERATE,
    timeout: Optional[float] = None,
    max_duration: Optional[float] = None,
    language: str = "tr",
) -> str:
    """Capture speech and return the recognised transcription."""

    if np is None:
        raise SpeechToTextError("numpy kütüphanesi eksik. `pip install numpy` komutunu çalıştırın.")

    audio = listen_until_silence(
        threshold=threshold,
        silence_duration=silence_duration,
        samplerate=samplerate,
        timeout=timeout,
        max_duration=max_duration,
    )

    if audio.size == 0:
        LOGGER.info("🗣️ Algılanan konuşma: (boş)")
        return ""

    LOGGER.info("🧠 Ses metne dönüştürülüyor...")
    model_id, device, model = _load_whisper_model()

    fp16 = device == "cuda"

    try:
        result = model.transcribe(audio, language=language, fp16=fp16)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise SpeechToTextError(
            "Whisper transkripsiyonu başarısız: %s. Model kimliği: %s" % (exc, model_id)
        ) from exc

    text = str(result.get("text", "")).strip()
    LOGGER.info("🗣️ Algılanan konuşma: %s", text)
    return text


__all__ = [
    "SpeechToTextError",
    "listen_until_silence",
    "transcribe_audio",
]
