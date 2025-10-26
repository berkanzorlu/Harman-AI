"""Vision helpers bridging the existing automation stack."""
from __future__ import annotations

from assistant.automation.vision import capture_screen_text, highlight_screen_region, find_on_screen

__all__ = [
    "capture_screen_text",
    "highlight_screen_region",
    "find_on_screen",
]
