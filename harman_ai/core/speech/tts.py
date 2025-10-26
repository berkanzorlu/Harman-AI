"""Wrapper around XTTS synthesiser."""
from __future__ import annotations

import logging
from typing import Optional

from assistant.speech.speech import SpeechSynthesizer, SpeechEngineUnavailable

LOGGER = logging.getLogger(__name__)


class SpeechSynthesisService:
    """Facade over the XTTS-powered synthesiser."""

    def __init__(self, voice_tone: Optional[str] = None, voice_language: str = "tr") -> None:
        self._synth = SpeechSynthesizer(voice_tone=voice_tone or "Tanja Adelina", voice_language=voice_language)

    def speak(self, text: str) -> None:
        try:
            self._synth.speak(text)
        except SpeechEngineUnavailable as exc:
            LOGGER.error("Speech engine unavailable: %s", exc)
            raise

    def set_voice(self, tone: str) -> None:
        self._synth.set_voice_tone(tone)

    def available_voices(self) -> list[str]:
        return self._synth.available_voices()
