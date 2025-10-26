"""PDF reading helpers."""

from __future__ import annotations

try:  # pragma: no cover - optional dependency
    import PyPDF2
except ImportError:  # pragma: no cover - optional dependency
    PyPDF2 = None  # type: ignore


class PDFUnavailable(RuntimeError):
    pass


def extract_text(path: str) -> str:
    if PyPDF2 is None:
        raise PDFUnavailable("PyPDF2 kütüphanesi eksik. `pip install PyPDF2` komutunu çalıştırın.")
    reader = PyPDF2.PdfReader(path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def summarize(path: str, sentences: int = 5) -> str:
    text = extract_text(path)
    chunks = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(chunks[:sentences])


__all__ = ["extract_text", "summarize", "PDFUnavailable"]

