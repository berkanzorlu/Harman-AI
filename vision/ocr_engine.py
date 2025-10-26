"""
Author: Harman AI Codex Team
Purpose: Provide OCR services for screenshots and documents.
TODOs:
    - Integrate actual OCR engines with language detection.
    - Implement confidence scoring and bounding boxes.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


@dataclass
class OCRResult:
    """OCR result payload."""

    text: str
    language: str
    confidence: float


class OCREngine:
    """Multi-language OCR pipeline using pluggable providers."""

    def __init__(self) -> None:
        self._providers = ["Tesseract", "EasyOCR"]

    def available_providers(self) -> List[str]:
        """Return the list of supported OCR providers."""

        return self._providers

    def recognize_text(self, image_path: Path, language: str = "eng") -> OCRResult:
        """Perform OCR on the image path."""

        text = f"Recognized text from {image_path.name} (lang={language})."
        return OCRResult(text=text, language=language, confidence=0.8)


__all__ = ["OCREngine", "OCRResult"]
