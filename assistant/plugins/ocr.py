"""OCR helper built on pytesseract."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

try:  # pragma: no cover - optional dependency
    import pytesseract
    from PIL import Image
except ImportError:  # pragma: no cover - optional dependency
    pytesseract = None  # type: ignore
    Image = None  # type: ignore


class OCRUnavailable(RuntimeError):
    pass


def read_text(path: str, language: str = "tur+eng", tesseract_cmd: Optional[str] = None) -> str:
    if pytesseract is None or Image is None:
        raise OCRUnavailable(
            "pytesseract ve pillow kütüphaneleri eksik. `pip install pytesseract pillow` komutunu çalıştırın."
        )
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    image = Image.open(Path(path))
    return pytesseract.image_to_string(image, lang=language)


__all__ = ["read_text", "OCRUnavailable"]

