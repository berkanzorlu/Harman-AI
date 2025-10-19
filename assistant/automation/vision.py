"""Screen understanding helpers for Harman.

These helpers combine screenshot capture, OCR and optional translation so the
assistant can answer questions about what is currently visible on screen.
They also provide utilities to locate and click elements that match on-screen
text or reference image templates.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import tempfile
import time
from pathlib import Path
from typing import Iterable, Optional, Sequence, Tuple

from assistant.automation import system
from assistant.plugins.ocr import OCRUnavailable, read_text, read_text_data

try:  # pragma: no cover - optional dependency
    from googletrans import Translator  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    Translator = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import pyautogui
except ImportError:  # pragma: no cover - optional dependency
    pyautogui = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import cv2  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    cv2 = None  # type: ignore


class ScreenInsightUnavailable(RuntimeError):
    """Raised when the screen content cannot be analysed."""


_LAST_CAPTURE: tuple[float, Optional[str], Optional[str]] = (0.0, None, None)
_TEXT_MATCH_THRESHOLD = 0.7


def _temporary_capture_path() -> Path:
    stamp = int(time.time() * 1000)
    return Path(tempfile.gettempdir()) / f"harman_screen_{stamp}.png"


def _normalise(text: str) -> str:
    return " ".join(text.lower().split())


@dataclass
class _WordBox:
    text: str
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    @property
    def center(self) -> Tuple[int, int]:
        return (self.left + self.width // 2, self.top + self.height // 2)


def _words_from_entries(entries: Iterable[dict[str, int | str]]) -> list[_WordBox]:
    words: list[_WordBox] = []
    for entry in entries:
        try:
            text = str(entry.get("text", "")).strip()
        except AttributeError:
            continue
        if not text:
            continue
        try:
            left = int(entry.get("left", 0))
            top = int(entry.get("top", 0))
            width = int(entry.get("width", 0))
            height = int(entry.get("height", 0))
        except (TypeError, ValueError):
            continue
        if width <= 0 or height <= 0:
            continue
        words.append(_WordBox(text=text, left=left, top=top, width=width, height=height))
    return words


def _combine_boxes(boxes: Sequence[_WordBox]) -> _WordBox:
    left = min(box.left for box in boxes)
    top = min(box.top for box in boxes)
    right = max(box.right for box in boxes)
    bottom = max(box.bottom for box in boxes)
    return _WordBox(
        text=" ".join(box.text for box in boxes),
        left=left,
        top=top,
        width=max(1, right - left),
        height=max(1, bottom - top),
    )


def _best_text_match(words: Sequence[_WordBox], query: str) -> Optional[_WordBox]:
    if not words:
        return None
    normalised_query = _normalise(query)
    if not normalised_query:
        return None
    query_tokens = normalised_query.split()
    best: tuple[float, _WordBox] | None = None
    max_window = max(1, min(len(query_tokens) + 1, 6))

    for start in range(len(words)):
        for length in range(1, min(max_window, len(words) - start + 1)):
            window = words[start : start + length]
            combined = _normalise(" ".join(word.text for word in window))
            if not combined:
                continue
            ratio = SequenceMatcher(None, combined, normalised_query).ratio()
            if normalised_query in combined or ratio >= _TEXT_MATCH_THRESHOLD:
                box = _combine_boxes(window)
                score = ratio if normalised_query not in combined else 1.0
                if best is None or score > best[0]:
                    best = (score, box)
    if best:
        return best[1]
    return None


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


def locate_text_on_screen(query: str, language: str = "tur+eng") -> Tuple[int, int]:
    """Return the screen coordinates of the text that best matches ``query``."""

    if not query.strip():
        raise ScreenInsightUnavailable("Bulunacak metni belirtmelisiniz.")

    text, path = capture_screen_text(language=language)
    if not path:
        raise ScreenInsightUnavailable("Ekran görüntüsü alınamadı.")

    try:
        entries = read_text_data(str(path), language=language)
    except OCRUnavailable as exc:
        raise ScreenInsightUnavailable(str(exc)) from exc
    finally:
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:  # pragma: no cover - best effort cleanup
            pass

    words = _words_from_entries(entries)
    match = _best_text_match(words, query)
    if not match:
        raise ScreenInsightUnavailable(f"'{query}' ifadesi ekranda bulunamadı.")

    _LAST_CAPTURE = (time.time(), text, None)
    return match.center


def _locate_image_on_screen(template_path: Path) -> Optional[Tuple[int, int]]:
    if pyautogui is None:
        raise ScreenInsightUnavailable(
            "Görsel arama için pyautogui gerekli. `pip install pyautogui opencv-python` komutunu çalıştırın."
        )
    kwargs = {}
    if cv2 is not None:
        kwargs["confidence"] = 0.85
    try:
        region = pyautogui.locateOnScreen(str(template_path), **kwargs)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise ScreenInsightUnavailable(f"Şablon aranırken hata oluştu: {exc}") from exc
    if not region:
        return None
    center_x = int(region.left + region.width / 2)
    center_y = int(region.top + region.height / 2)
    return center_x, center_y


def click_screen_target(target: str, language: str = "tur+eng") -> Tuple[int, int, str]:
    """Click the on-screen element matching ``target``.

    ``target`` may be a piece of text to locate via OCR or a path to an image
    template. Returns the coordinates that were clicked and the detection mode
    used (``"text"`` or ``"image"``).
    """

    if pyautogui is None:
        raise ScreenInsightUnavailable(
            "Ekrana tıklamak için pyautogui kütüphanesi gerekli. `pip install pyautogui` komutunu çalıştırın."
        )

    trimmed = target.strip()
    if not trimmed:
        raise ScreenInsightUnavailable("Tıklanacak hedefi belirtmelisiniz.")

    template_path = Path(trimmed)
    mode = "text"
    if template_path.exists():
        mode = "image"
        coordinates = _locate_image_on_screen(template_path)
        if coordinates is None:
            raise ScreenInsightUnavailable(f"{template_path} görüntüsü ekranda bulunamadı.")
    else:
        coordinates = locate_text_on_screen(trimmed, language=language)

    try:
        pyautogui.moveTo(coordinates[0], coordinates[1], duration=0.15)
        pyautogui.click()
    except Exception as exc:  # pragma: no cover - runtime guard
        raise ScreenInsightUnavailable(f"Fare işlemi başarısız oldu: {exc}") from exc
    return coordinates[0], coordinates[1], mode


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
    "locate_text_on_screen",
    "click_screen_target",
]

