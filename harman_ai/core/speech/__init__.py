"""Speech subsystem wrappers for Harman AI Supreme."""

from .stt import SpeechToTextService
from .tts import SpeechSynthesisService

__all__ = ["SpeechToTextService", "SpeechSynthesisService"]
