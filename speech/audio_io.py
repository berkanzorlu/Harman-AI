"""
Author: Harman AI Codex Team
Purpose: Manage audio input and output routing.
TODOs:
    - Implement WASAPI loopback capture.
    - Support multiple microphone devices and latency tuning.
"""
from __future__ import annotations

import contextlib
import logging
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional

try:  # pragma: no cover - optional dependency
    import numpy as np
except Exception:  # pragma: no cover - degrade gracefully
    np = None  # type: ignore

logger = logging.getLogger(__name__)

try:  # pragma: no cover - optional dependency
    import sounddevice as sd
except Exception:  # pragma: no cover - gracefully degrade when package missing
    sd = None  # type: ignore


@dataclass
class AudioDevice:
    """Representation of an audio device."""

    name: str
    device_id: str
    is_input: bool


@dataclass
class AudioCaptureConfig:
    """Configuration describing how microphone capture should be performed."""

    sample_rate: int = 16_000
    channels: int = 1
    dtype: str = "float32"
    duration_seconds: float = 5.0


class AudioIO:
    """Manage audio routing between microphones and speakers."""

    def __init__(self, config: Optional[AudioCaptureConfig] = None) -> None:
        self._config = config or AudioCaptureConfig()

    @property
    def config(self) -> AudioCaptureConfig:
        """Return the immutable capture configuration currently in use."""

        return self._config

    def list_devices(self) -> List[AudioDevice]:
        """Return available audio devices or provide a graceful fallback."""

        if sd is None:
            logger.warning("sounddevice not available, returning fallback audio devices")
            return [
                AudioDevice(name="Default Microphone", device_id="default-input", is_input=True),
                AudioDevice(name="Default Speakers", device_id="default-output", is_input=False),
            ]

        devices: List[AudioDevice] = []
        try:
            for index, info in enumerate(sd.query_devices()):  # pragma: no cover - requires hardware
                devices.append(
                    AudioDevice(
                        name=info.get("name", f"Device {index}"),
                        device_id=str(index),
                        is_input=bool(info.get("max_input_channels", 0)),
                    )
                )
        except Exception as exc:  # pragma: no cover - hardware interaction
            logger.warning("Audio device sorgusu başarısız oldu: %s", exc)
            return [
                AudioDevice(name="Default Microphone", device_id="default-input", is_input=True),
                AudioDevice(name="Default Speakers", device_id="default-output", is_input=False),
            ]
        return devices

    def default_input_device(self) -> Optional[AudioDevice]:
        """Return the default input device if one is known."""

        for device in self.list_devices():
            if device.is_input:
                return device
        return None

    def record_phrase(self, duration: Optional[float] = None) -> Optional[np.ndarray]:
        """Capture audio from the default microphone.

        When `sounddevice` is unavailable or a microphone cannot be accessed,
        the method returns ``None`` rather than raising an exception so that the
        caller can gracefully inform the user.
        """

        if sd is None:  # pragma: no cover - depends on optional package
            logger.error("Cannot capture audio because sounddevice is not installed")
            return None

        if np is None:  # pragma: no cover - depends on optional package
            logger.error("NumPy bulunamadı; mikrofon kaydı devre dışı")
            return None

        seconds = duration or self._config.duration_seconds
        sample_count = int(seconds * self._config.sample_rate)
        logger.debug("Recording %s seconds of audio", seconds)
        try:
            frames = sd.rec(
                sample_count,
                samplerate=self._config.sample_rate,
                channels=self._config.channels,
                dtype=self._config.dtype,
            )
            sd.wait()
        except Exception as exc:  # pragma: no cover - hardware interaction
            logger.exception("Audio capture failed: %s", exc)
            return None

        return np.array(frames).reshape(-1, self._config.channels)

    def record_phrase_to_file(self, output_path: Path, duration: Optional[float] = None) -> Optional[Path]:
        """Record microphone audio and persist it to a wave file."""

        frames = self.record_phrase(duration=duration)
        if frames is None:
            return None

        if np is None:  # pragma: no cover - depends on optional package
            logger.error("NumPy bulunamadı; dalga dosyası yazılamıyor")
            return None

        audio = np.clip(frames[:, 0], -1.0, 1.0)  # always use first channel for mono mixdown
        int_audio = (audio * np.iinfo(np.int16).max).astype(np.int16)

        with contextlib.closing(wave.open(str(output_path), "wb")) as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(self._config.sample_rate)
            wav_file.writeframes(int_audio.tobytes())

        logger.debug("Audio written to %s", output_path)
        return output_path

    def stream_microphone(self, chunk_duration: float = 0.5) -> Iterable[np.ndarray]:
        """Yield microphone audio chunks for as-long-as-possible listening sessions."""

        if sd is None:  # pragma: no cover - depends on optional package
            logger.error("Cannot stream audio because sounddevice is not installed")
            return []

        if np is None:  # pragma: no cover - depends on optional package
            logger.error("NumPy bulunamadı; gerçek zamanlı akış devre dışı")
            return []

        chunk_samples = int(chunk_duration * self._config.sample_rate)
        try:
            with sd.InputStream(
                channels=self._config.channels,
                samplerate=self._config.sample_rate,
                dtype=self._config.dtype,
            ) as stream:  # pragma: no cover - requires hardware
                while True:
                    chunk, _overflow = stream.read(chunk_samples)
                    yield np.array(chunk).reshape(-1, self._config.channels)
        except Exception as exc:  # pragma: no cover - hardware interaction
            logger.exception("Audio streaming failed: %s", exc)


__all__ = ["AudioIO", "AudioDevice", "AudioCaptureConfig"]
