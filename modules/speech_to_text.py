"""Streaming speech-to-text utilities powered by faster-whisper."""

from __future__ import annotations

import logging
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
except ImportError:  # pragma: no cover - optional dependency
    WhisperModel = None  # type: ignore


LOGGER = logging.getLogger(__name__)

SAMPLERATE = 16_000
CHANNELS = 1
DEFAULT_SILENCE_THRESHOLD = 0.01
DEFAULT_SILENCE_DURATION = 1.5

_MODEL_LOCK = threading.Lock()
_WHISPER_MODEL: Optional[WhisperModel] = None  # type: ignore[name-defined]


class SpeechToTextError(RuntimeError):
    """Raised when the streaming recogniser cannot operate."""


def _load_whisper_model() -> WhisperModel:
    """Load (or reuse) the quantised Whisper Small model."""

    if WhisperModel is None:  # pragma: no cover - optional dependency
        raise SpeechToTextError(
            "faster-whisper kütüphanesi eksik. `pip install faster-whisper` komutunu çalıştırın."
        )

    compute_type = "int8"
    device = "cpu"

    try:  # pragma: no cover - optional dependency
        import torch
    except ImportError:  # pragma: no cover - optional dependency
        torch = None  # type: ignore

    if torch is not None and torch.cuda.is_available():  # pragma: no cover - hardware dependent
        device = "cuda"
        compute_type = "float16"

    global _WHISPER_MODEL
    with _MODEL_LOCK:
        if _WHISPER_MODEL is None:
            LOGGER.info("🔎 Yükleniyor: Whisper Small (quantized) (%s, %s)", device, compute_type)
            _WHISPER_MODEL = WhisperModel(
                "small",
                device=device,
                compute_type=compute_type,
            )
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
            sampling_rate=samplerate,
        )
    except Exception as exc:  # pragma: no cover - runtime guard
        raise SpeechToTextError(f"Whisper transkripsiyonu başarısız: {exc}") from exc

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

