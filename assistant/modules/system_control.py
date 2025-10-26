"""System-level helper functions for the Harman assistant."""
from __future__ import annotations

import ctypes
import logging
import threading
import time
from typing import Dict

_LOGGER = logging.getLogger(__name__)

_EWX_REBOOT = 0x00000002
_EWX_LOGOFF = 0x00000000


def schedule_restart(delay_seconds: int) -> None:
    """Restart Windows after ``delay_seconds`` seconds using Win32 APIs."""

    if delay_seconds < 0:
        raise ValueError("Delay must be non-negative")

    def _worker() -> None:
        _LOGGER.info("Scheduled restart in %s seconds", delay_seconds)
        time.sleep(delay_seconds)
        _LOGGER.debug("Triggering ExitWindowsEx for reboot")
        ctypes.windll.user32.ExitWindowsEx(_EWX_REBOOT, 0)  # type: ignore[attr-defined]

    threading.Thread(target=_worker, daemon=True).start()


def logoff() -> None:
    """Log the current user off the session."""

    _LOGGER.info("Logging off the current user")
    ctypes.windll.user32.ExitWindowsEx(_EWX_LOGOFF, 0)  # type: ignore[attr-defined]


def session_state() -> Dict[str, int]:
    """Return minimal information about the current session."""

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    hwnd = user32.GetForegroundWindow()
    process_id = ctypes.c_ulong()
    thread_id = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
    session = kernel32.WTSGetActiveConsoleSessionId()
    return {
        "foreground_window": int(hwnd),
        "thread_id": int(thread_id),
        "process_id": int(process_id.value),
        "session_id": int(session),
    }


__all__ = ["schedule_restart", "logoff", "session_state"]
