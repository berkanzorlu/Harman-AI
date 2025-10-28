"""Example module that adjusts the screen brightness on Windows."""
from __future__ import annotations

import logging
from typing import Optional

_LOGGER = logging.getLogger(__name__)

try:
    import screen_brightness_control as sbc
except ImportError:  # pragma: no cover - optional dependency
    sbc = None  # type: ignore[assignment]


def set_brightness(level: int, display: Optional[int] = None) -> None:
    """Set the screen brightness to ``level`` (0-100)."""

    if level < 0 or level > 100:
        raise ValueError("Brightness level must be between 0 and 100")
    if sbc is None:
        raise RuntimeError(
            "screen_brightness_control is not installed. Install it with 'pip install screen-brightness-control'."
        )
    _LOGGER.info("Setting brightness to %s", level)
    if display is None:
        sbc.set_brightness(level)
    else:
        sbc.set_brightness(level, display=display)


def get_brightness(display: Optional[int] = None) -> int:
    if sbc is None:
        raise RuntimeError(
            "screen_brightness_control is not installed. Install it with 'pip install screen-brightness-control'."
        )
    if display is None:
        level = sbc.get_brightness()[0]
    else:
        level = sbc.get_brightness(display=display)[0]
    _LOGGER.debug("Current brightness: %s", level)
    return int(level)


__all__ = ["set_brightness", "get_brightness"]
