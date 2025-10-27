"""OCR helper with Tesseract and EasyOCR fallbacks."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, TYPE_CHECKING

try:  # pragma: no cover - optional dependency
    import pytesseract
    from pytesseract import Output, TesseractNotFoundError
    from PIL import Image
except ImportError:  # pragma: no cover - optional dependency
    pytesseract = None  # type: ignore
    Output = None  # type: ignore
    Image = None  # type: ignore
    TesseractNotFoundError = RuntimeError  # type: ignore

try:  # pragma: no cover - optional dependency
    import easyocr
except ImportError:  # pragma: no cover - optional dependency
    easyocr = None  # type: ignore

if TYPE_CHECKING:  # pragma: no cover - type hints only
    from easyocr import Reader
else:  # pragma: no cover - runtime fallback when easyocr yok
    Reader = object  # type: ignore


_EASY_READER: "Reader | None" = None


class OCRUnavailable(RuntimeError):
    pass


def _ensure_easyocr_reader(language: str) -> "Reader":
    if easyocr is None:  # pragma: no cover - optional dependency
        raise OCRUnavailable(
            "EasyOCR modülü yüklü değil. `pip install easyocr` komutunu çalıştırın."
        )
    global _EASY_READER
    if _EASY_READER is not None:
        return _EASY_READER
    languages = [code.strip() for code in language.replace(",", ";").replace("+", ";").split(";") if code.strip()]
    if not languages:
        languages = ["en"]
    use_gpu = False
    try:  # pragma: no cover - GPU availability check
        import torch

        use_gpu = bool(torch.cuda.is_available())
    except Exception:
        use_gpu = False
    _EASY_READER = easyocr.Reader(languages, gpu=use_gpu)
    return _EASY_READER


def read_text(path: str, language: str = "tur+eng", tesseract_cmd: Optional[str] = None) -> str:
    try:
        if pytesseract is None or Image is None:
            raise OCRUnavailable
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        image = Image.open(Path(path))
        try:
            return pytesseract.image_to_string(image, lang=language)
        except TesseractNotFoundError as exc:
            raise OCRUnavailable from exc
    except OCRUnavailable:
        reader = _ensure_easyocr_reader(language)
        result = reader.readtext(str(Path(path)), detail=0)
        return "\n".join(segment.strip() for segment in result if segment.strip())


def read_text_data(
    path: str,
    language: str = "tur+eng",
    tesseract_cmd: Optional[str] = None,
) -> list[dict[str, int | str]]:
    """Return OCR word-level bounding boxes for the given image."""

    if pytesseract is not None and Image is not None and Output is not None:
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        image = Image.open(Path(path))
        try:
            data = pytesseract.image_to_data(image, lang=language, output_type=Output.DICT)
        except TesseractNotFoundError:
            data = None
        else:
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
            if results:
                return results

    reader = _ensure_easyocr_reader(language)
    detections = reader.readtext(str(Path(path)), detail=1)
    results = []
    for box, text, _confidence in detections:
        if not text:
            continue
        xs = [point[0] for point in box]
        ys = [point[1] for point in box]
        left = int(min(xs))
        top = int(min(ys))
        width = int(max(xs) - left)
        height = int(max(ys) - top)
        results.append(
            {
                "text": text.strip(),
                "left": left,
                "top": top,
                "width": max(width, 1),
                "height": max(height, 1),
            }
        )
    return results


__all__ = ["read_text", "read_text_data", "OCRUnavailable"]

