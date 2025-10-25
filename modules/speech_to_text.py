"""Streaming speech-to-text utilities powered by faster-whisper."""

from __future__ import annotations

import logging
import os
import queue
import threading
import time
from typing import Iterable, Optional

try:  # pragma: no cover - optional dependency
    import numpy as np
except ImportError:  # pragma: no cover - optional dependency
    np = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import sounddevice as sd
except ImportError:  # pragma: no cover - optional dependency
    sd = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from faster_whisper import WhisperModel
    _WHISPER_IMPORT_ERROR: Optional[BaseException] = None
except Exception as exc:  # pragma: no cover - optional dependency
    WhisperModel = None  # type: ignore
    _WHISPER_IMPORT_ERROR = exc


LOGGER = logging.getLogger(__name__)

SAMPLERATE = 16_000
CHANNELS = 1
DEFAULT_SILENCE_THRESHOLD = 0.01
DEFAULT_SILENCE_DURATION = 1.5
DEFAULT_MODEL_ENV = "WHISPER_MODEL_ID"
DEFAULT_MODEL_CPU = "small-int8"
DEFAULT_MODEL_GPU = "small-int8"

_MODEL_LOCK = threading.Lock()
_WHISPER_MODEL: Optional[WhisperModel] = None  # type: ignore[name-defined]


class SpeechToTextError(RuntimeError):
    """Raised when the streaming recogniser cannot operate."""


def _load_whisper_model() -> WhisperModel:
    """Load (or reuse) the Whisper model with sensible fallbacks."""

    if WhisperModel is None:  # pragma: no cover - optional dependency
        detail = ""
        if '_WHISPER_IMPORT_ERROR' in globals() and _WHISPER_IMPORT_ERROR is not None:
            detail = f" ({_WHISPER_IMPORT_ERROR})"
        raise SpeechToTextError(
            "faster-whisper kütüphanesi eksik veya yüklenemedi. `pip install faster-whisper` komutunu "
            f"çalıştırın ve CTranslate2/ffmpeg bağımlılıklarını doğrulayın.{detail}"
        )

    try:  # pragma: no cover - optional dependency
        import torch
    except ImportError:  # pragma: no cover - optional dependency
        torch = None  # type: ignore

    preferred_id = os.environ.get(DEFAULT_MODEL_ENV, "").strip()
    if not preferred_id:
        preferred_id = DEFAULT_MODEL_GPU if torch is not None and torch.cuda.is_available() else DEFAULT_MODEL_CPU

    device = "cuda" if torch is not None and torch.cuda.is_available() else "cpu"
    if device == "cuda":
        compute_type = "int8_float16" if "int8" in preferred_id else "float16"
    else:
        compute_type = "int8"

    global _WHISPER_MODEL
    with _MODEL_LOCK:
        if _WHISPER_MODEL is not None:
            return _WHISPER_MODEL

        def _instantiate(model_id: str, *, device_name: str, compute: str) -> WhisperModel:
            LOGGER.info("🔎 Yükleniyor: Whisper modeli %s (%s, %s)", model_id, device_name, compute)
            try:
                return WhisperModel(model_id, device=device_name, compute_type=compute)
            except Exception as exc:  # pragma: no cover - runtime guard
                raise SpeechToTextError(
                    "Whisper modeli yüklenemedi: %s. Lütfen faster-whisper, ffmpeg-python ve numpy kurulumlarını "
                    "kontrol edin." % exc
                ) from exc

        try:
            _WHISPER_MODEL = _instantiate(preferred_id, device_name=device, compute=compute_type)
        except SpeechToTextError:
            if device == "cuda":  # GPU kurulumu başarısızsa CPU'ya düş
                LOGGER.warning(
                    "Whisper modeli GPU'da başlatılamadı, CPU moduna geçiliyor. CUDA sürücülerinizi kontrol edin."
                )
                _WHISPER_MODEL = _instantiate(DEFAULT_MODEL_CPU, device_name="cpu", compute="int8")
            else:
                raise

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
    model = _load_whisper_model()

    segments: Iterable[object]
    try:
        segments, _ = model.transcribe(  # type: ignore[assignment]
            audio,
            language=language,
            vad_filter=False,
            beam_size=5,
            temperature=0.0,
        )
    except Exception as exc:  # pragma: no cover - runtime guard
        raise SpeechToTextError(
            "Whisper transkripsiyonu başarısız: %s. Gerekirse WHISPER_MODEL_ID ortam değişkeni ile farklı bir "
            "model seçmeyi deneyin." % exc
        ) from exc

    texts: list[str] = []
    for segment in segments:
        text = getattr(segment, "text", None)
        if not text:
            continue
        texts.append(str(text).strip())

    transcript = " ".join(texts).strip()
    LOGGER.info("🗣️ Algılanan konuşma: %s", transcript)
    return transcript


__all__ = [
    "SpeechToTextError",
    "listen_until_silence",
    "transcribe_audio",
]

