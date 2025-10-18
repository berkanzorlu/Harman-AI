"""System level helpers (clipboard, screenshots, etc.)."""

from __future__ import annotations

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


__all__ = ["copy_to_clipboard", "read_clipboard", "take_screenshot"]

