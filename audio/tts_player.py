"""Threaded TTS playback helper with stop support."""

from __future__ import annotations

import threading
from typing import Optional

from assistant.speech.speech import SpeechEngineUnavailable, SpeechSynthesizer


class TTSAudioPlayer:
    """Runs speech synthesis in a background thread and allows interruption."""

    def __init__(self, synthesizer: SpeechSynthesizer) -> None:
        self.synthesizer = synthesizer
        self._stop_signal = threading.Event()
        self._done = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._last_error: Optional[Exception] = None

    # ------------------------------------------------------------------
    # Playback controls
    # ------------------------------------------------------------------
    def speak(self, text: str) -> None:
        with self._lock:
            self.stop()
            self._done.clear()
            self._stop_signal.clear()
            self._last_error = None
            self._thread = threading.Thread(
                target=self._run,
                args=(text,),
                name="TTSAudioPlayer",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        self._stop_signal.set()
        self.synthesizer.stop()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=1.0)
        self._thread = None
        self._done.set()

    def wait_until_complete(self, timeout: Optional[float] = None) -> None:
        self._done.wait(timeout=timeout)

    @property
    def is_playing(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    @property
    def last_error(self) -> Optional[Exception]:
        return self._last_error

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _run(self, text: str) -> None:
        try:
            self.synthesizer.speak(text, stop_signal=self._stop_signal)
        except SpeechEngineUnavailable as exc:
            self._last_error = exc
        except Exception as exc:  # pragma: no cover - runtime guard
            self._last_error = exc
        finally:
            self._done.set()
            self._stop_signal.clear()


__all__ = ["TTSAudioPlayer"]
