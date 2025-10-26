"""Wrapper around the project speech-to-text providers."""
from __future__ import annotations

import logging
from typing import Optional

from modules import speech_to_text
from modules.speech_to_text import SpeechToTextError

LOGGER = logging.getLogger(__name__)


class SpeechToTextService:
    """Facade for Harman AI STT capabilities."""

    def __init__(self) -> None:
        LOGGER.debug("SpeechToTextService initialised")

    def transcribe(self, *, timeout: Optional[int] = None, language: str = "tr") -> str:
        try:
            return speech_to_text.transcribe_audio(timeout=timeout, language=language)
        except SpeechToTextError as exc:
            LOGGER.error("Speech recognition failed: %s", exc)
            raise
