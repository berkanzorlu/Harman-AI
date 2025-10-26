"""
Author: Harman AI Codex Team
Purpose: High-level voice assistant orchestration for speech I/O.
TODOs:
    - Integrate wake word detection and continuous VAD monitoring.
    - Connect to real-time transcription streaming for faster responses.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from core.orchestrator import Orchestrator
from speech.audio_io import AudioIO, AudioCaptureConfig
from speech.stt import SpeechToText
from speech.tts import TextToSpeech

logger = logging.getLogger(__name__)


ResultCallback = Callable[[str, dict], None]


@dataclass
class VoiceAssistantConfig:
    """Configuration used by :class:`VoiceAssistant`."""

    listen_duration: float = 5.0
    temp_audio_path: Path = Path("voice_capture.wav")
    auto_listen: bool = False


class VoiceAssistant:
    """Coordinate microphone capture, transcription, and spoken replies."""

    def __init__(
        self,
        orchestrator: Orchestrator,
        audio_io: Optional[AudioIO] = None,
        stt: Optional[SpeechToText] = None,
        tts: Optional[TextToSpeech] = None,
        config: Optional[VoiceAssistantConfig] = None,
    ) -> None:
        self._orchestrator = orchestrator
        self._config = config or VoiceAssistantConfig()
        capture_config = AudioCaptureConfig(duration_seconds=self._config.listen_duration)
        self._audio_io = audio_io or AudioIO(config=capture_config)
        self._stt = stt or SpeechToText(language="tr-TR")
        self._tts = tts or TextToSpeech()
        self._result_callback: Optional[ResultCallback] = None
        self._listening = False
        self._thread: Optional[threading.Thread] = None

        if self._config.auto_listen:
            self.start_listening()

    def set_result_callback(self, callback: ResultCallback) -> None:
        """Register a callback invoked with `(user_text, orchestrator_payload)` pairs."""

        self._result_callback = callback

    def start_listening(self) -> None:
        """Begin an asynchronous loop that captures and processes speech."""

        if self._listening:
            return

        self._listening = True
        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()
        logger.debug("Voice assistant listening thread started")

    def stop_listening(self) -> None:
        """Stop the background microphone loop."""

        if not self._listening:
            return

        self._listening = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        logger.debug("Voice assistant listening thread stopped")

    @property
    def is_listening(self) -> bool:
        """Expose the listening state for UI bindings."""

        return self._listening

    def process_text(self, text: str) -> Optional[dict]:
        """Process already-transcribed user input through the orchestrator."""

        clean_text = text.strip()
        if not clean_text:
            logger.debug("Ignored empty transcription payload")
            return None

        logger.info("Voice assistant received text: %s", clean_text)
        payload = self._orchestrator.handle_user_input(clean_text)
        if self._result_callback:
            try:
                self._result_callback(clean_text, payload)
            except Exception:  # pragma: no cover - guard UI callbacks
                logger.exception("Voice assistant callback raised an exception")

        message = payload.get("response", {}).get("message")
        if message:
            self._tts.speak(message)
        return payload

    def _listen_loop(self) -> None:
        """Blocking loop that continuously records phrases and processes them."""

        while self._listening:
            transcription = self._stt.transcribe_microphone(
                self._audio_io,
                duration=self._config.listen_duration,
                temp_path=self._config.temp_audio_path,
            )
            if transcription:
                self.process_text(transcription)


__all__ = ["VoiceAssistant", "VoiceAssistantConfig"]
