"""System level helpers (clipboard, screenshots, etc.)."""

from __future__ import annotations

"""System level helpers (clipboard, screenshots, media keys)."""

import platform
from pathlib import Path

try:  # pragma: no cover - optional dependency
    import pyperclip
except ImportError:  # pragma: no cover - optional dependency
    pyperclip = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import pyautogui
except ImportError:  # pragma: no cover - optional dependency
    pyautogui = None  # type: ignore


WINDOWS_ONLY_MESSAGE = "Bu özellik yalnızca Windows üzerinde kullanılabilir."


def copy_to_clipboard(text: str) -> None:
    if pyperclip is None:
        raise RuntimeError("pyperclip kütüphanesi eksik. `pip install pyperclip` komutunu çalıştırın.")
    pyperclip.copy(text)


def read_clipboard() -> str:
    if pyperclip is None:
        raise RuntimeError("pyperclip kütüphanesi eksik. `pip install pyperclip` komutunu çalıştırın.")
    return pyperclip.paste()


def take_screenshot(path: str) -> Path:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    output = Path(path)
    screenshot = pyautogui.screenshot()
    screenshot.save(output)
    return output


def control_media(action: str) -> None:
    """Send common media key presses (play/pause, next, etc.)."""

    if platform.system() != "Windows":
        raise RuntimeError(WINDOWS_ONLY_MESSAGE)
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")

    normalized = action.strip().lower().replace(" ", "_")
    key_map = {
        "oynat": "playpause",
        "oynat_dur": "playpause",
        "durdur": "playpause",
        "durdurur": "playpause",
        "duraklat": "playpause",
        "sonraki": "nexttrack",
        "ileri": "nexttrack",
        "onceki": "prevtrack",
        "geri": "prevtrack",
        "sesi_artir": "volumeup",
        "sesi_azalt": "volumedown",
        "sessiz": "volumemute",
    }

    key = key_map.get(normalized, normalized)
    try:
        pyautogui.press(key)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(f"Medya tuşu gönderilemedi: {exc}") from exc


__all__ = ["copy_to_clipboard", "read_clipboard", "take_screenshot", "control_media"]

