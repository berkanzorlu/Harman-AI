"""OCR helper built on pytesseract."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

try:  # pragma: no cover - optional dependency
    import pytesseract
    from pytesseract import Output, TesseractNotFoundError
    from PIL import Image
except ImportError:  # pragma: no cover - optional dependency
    pytesseract = None  # type: ignore
    Output = None  # type: ignore
    Image = None  # type: ignore
    TesseractNotFoundError = RuntimeError  # type: ignore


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
    try:
        return pytesseract.image_to_string(image, lang=language)
    except TesseractNotFoundError as exc:
        raise OCRUnavailable(
            "Tesseract bulunamadı. Lütfen Tesseract OCR'i kurup PATH değişkenine ekleyin."
        ) from exc


def read_text_data(
    path: str,
    language: str = "tur+eng",
    tesseract_cmd: Optional[str] = None,
) -> list[dict[str, int | str]]:
    """Return OCR word-level bounding boxes for the given image."""

    if pytesseract is None or Image is None or Output is None:
        raise OCRUnavailable(
            "pytesseract ve pillow kütüphaneleri eksik. `pip install pytesseract pillow` komutunu çalıştırın."
        )
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    image = Image.open(Path(path))
    try:
        data = pytesseract.image_to_data(image, lang=language, output_type=Output.DICT)
    except TesseractNotFoundError as exc:
        raise OCRUnavailable(
            "Tesseract bulunamadı. Lütfen Tesseract OCR'i kurup PATH değişkenine ekleyin."
        ) from exc
    results: list[dict[str, int | str]] = []
    text_entries = data.get("text") or []
    for index, raw in enumerate(text_entries):
        if not isinstance(raw, str):
            continue
        cleaned = raw.strip()
        if not cleaned:
            continue
        try:
            left = int(data.get("left", [])[index])
            top = int(data.get("top", [])[index])
            width = int(data.get("width", [])[index])
            height = int(data.get("height", [])[index])
        except (ValueError, IndexError, TypeError):
            continue
        results.append(
            {
                "text": cleaned,
                "left": left,
                "top": top,
                "width": width,
                "height": height,
            }
        )
    return results


__all__ = ["read_text", "read_text_data", "OCRUnavailable"]

