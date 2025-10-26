"""Video analysis facade."""
from __future__ import annotations

from assistant.automation.media import extract_audio
from assistant.automation.vision import capture_screen_text

__all__ = ["extract_audio", "capture_screen_text"]
