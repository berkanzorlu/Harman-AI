"""Voice activity detection helper for barge-in support."""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

try:  # pragma: no cover - optional dependency
    import sounddevice as sd
except ImportError:  # pragma: no cover - optional dependency
    sd = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import webrtcvad
except ImportError:  # pragma: no cover - optional dependency
    webrtcvad = None  # type: ignore


LOGGER = logging.getLogger(__name__)


class VADUnavailable(RuntimeError):
    """Raised when real-time VAD monitoring cannot be initialised."""


class MicVADMonitor:
    """Continuously monitors microphone input and detects sustained speech."""

    def __init__(
        self,
        on_speech: Callable[[], None],
        *,
        rate: int = 16_000,
        frame_ms: int = 20,
        min_speech_ms: int = 120,
        vad_mode: int = 2,
    ) -> None:
        if not self.is_supported():
            raise VADUnavailable("webrtcvad veya sounddevice kütüphanesi yüklü değil.")
        self._on_speech = on_speech
        self.rate = rate
        self.frame_ms = frame_ms
        self.min_speech_ms = max(frame_ms, min_speech_ms)
        self.vad_mode = max(0, min(3, vad_mode))
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._triggered = threading.Event()
        self._vad = webrtcvad.Vad(self.vad_mode)
        self._frame_bytes = int(self.rate * (self.frame_ms / 1000.0) * 2)
        self._frames_required = max(1, int(self.min_speech_ms / self.frame_ms))

    @staticmethod
    def is_supported() -> bool:
        return webrtcvad is not None and sd is not None

    @property
    def triggered(self) -> bool:
        return self._triggered.is_set()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._triggered.clear()
        self._thread = threading.Thread(target=self._run, name="MicVADMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=1.0)
        self._thread = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _run(self) -> None:
        frame_length = int(self.rate * (self.frame_ms / 1000.0))
        if frame_length <= 0:
            frame_length = int(self.rate * 0.02)
        try:
            with sd.RawInputStream(
                samplerate=self.rate,
                blocksize=frame_length,
                dtype="int16",
                channels=1,
            ) as stream:
                speech_frames = 0
                while not self._stop_event.is_set():
                    frame, _overflow = stream.read(frame_length)
                    if len(frame) < self._frame_bytes:
                        continue
                    if self._vad.is_speech(frame, self.rate):
                        speech_frames += 1
                        if speech_frames >= self._frames_required:
                            if not self._triggered.is_set():
                                self._triggered.set()
                                try:
                                    self._on_speech()
                                except Exception:  # pragma: no cover - runtime guard
                                    LOGGER.exception("MicVADMonitor on_speech callback failed")
                                break
                    else:
                        speech_frames = 0
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("Mikrofon dinlemesi başlatılamadı: %s", exc)


__all__ = ["MicVADMonitor", "VADUnavailable"]
