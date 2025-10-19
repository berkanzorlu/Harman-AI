"""Screen understanding helpers for Harman.

These helpers combine screenshot capture, OCR and optional translation so the
assistant can answer questions about what is currently visible on screen.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from typing import Optional, Tuple

from assistant.automation import system
from assistant.plugins.ocr import OCRUnavailable, read_text

try:  # pragma: no cover - optional dependency
    from googletrans import Translator  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    Translator = None  # type: ignore


class ScreenInsightUnavailable(RuntimeError):
    """Raised when the screen content cannot be analysed."""


_LAST_CAPTURE: tuple[float, Optional[str], Optional[str]] = (0.0, None, None)


def _temporary_capture_path() -> Path:
    stamp = int(time.time() * 1000)
    return Path(tempfile.gettempdir()) / f"harman_screen_{stamp}.png"


def capture_screen_text(language: str = "tur+eng") -> Tuple[str, Optional[Path]]:
    """Capture the active screen and return the recognised text.

    Returns the recognised text alongside the temporary screenshot path. The
    caller is responsible for removing the file when it is no longer needed.
    """

    output_path = _temporary_capture_path()
    screenshot_path = system.take_screenshot(str(output_path))
    try:
        text = read_text(str(screenshot_path), language=language)
    except OCRUnavailable as exc:
        raise ScreenInsightUnavailable(str(exc)) from exc

    cleaned = text.strip()
    if not cleaned:
        cleaned = "Ekranda okunabilir metin bulunamadı."
    global _LAST_CAPTURE
    _LAST_CAPTURE = (time.time(), cleaned, str(screenshot_path))
    return cleaned, screenshot_path


def _get_translator() -> Translator:
    if Translator is None:
        raise ScreenInsightUnavailable(
            "Çeviri için googletrans kütüphanesi gerekli. `pip install googletrans==4.0.0-rc1` komutunu çalıştırın."
        )
    return Translator(service_urls=("translate.googleapis.com",))


def translate_text(text: str, target_language: str = "tr", source_language: str = "auto") -> str:
    if not text.strip():
        return "Çevrilecek metin bulunamadı."
    translator = _get_translator()
    result = translator.translate(text, dest=target_language, src=source_language)
    return result.text


def translate_screen(target_language: str = "tr", source_language: str = "auto") -> str:
    """Capture the screen, translate its text and return the translated text."""

    text, path = capture_screen_text()
    translated = translate_text(text, target_language=target_language, source_language=source_language)
    if path:
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:  # pragma: no cover - best effort cleanup
            pass
    return translated


def last_capture() -> tuple[float, Optional[str], Optional[str]]:
    """Return information about the most recent capture for quick recall."""

    return _LAST_CAPTURE


__all__ = [
    "ScreenInsightUnavailable",
    "capture_screen_text",
    "translate_screen",
    "translate_text",
    "last_capture",
]

