"""Visual design helpers that leverage the Gemini image generation API."""

from __future__ import annotations

import base64
import logging
import mimetypes
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

from assistant.learning.knowledge import get_storage_root

try:  # pragma: no cover - optional dependency
    import google.generativeai as genai
except ImportError:  # pragma: no cover - optional dependency
    genai = None  # type: ignore


LOGGER = logging.getLogger(__name__)


class DesignServiceUnavailable(RuntimeError):
    """Raised when Gemini cannot be used for visual generation."""


_MODEL_CACHE: dict[tuple[str, str], "genai.GenerativeModel"] = {}


def _ensure_model(api_key: Optional[str], model_name: str):
    if genai is None:
        raise DesignServiceUnavailable(
            "google-generativeai kütüphanesi yüklü değil. `pip install google-generativeai` komutunu çalıştırın."
        )
    if not api_key:
        raise DesignServiceUnavailable(
            "Gemini API anahtarı bulunamadı. `GEMINI_API_KEY` ortam değişkenini ayarlayın."
        )

    cache_key = (api_key, model_name)
    model = _MODEL_CACHE.get(cache_key)
    if model is not None:
        return model

    genai.configure(api_key=api_key)
    try:
        model = genai.GenerativeModel(model_name)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise DesignServiceUnavailable(f"Gemini modeli başlatılamadı: {exc}") from exc

    _MODEL_CACHE[cache_key] = model
    return model


def _slugify(text: str) -> str:
    normalised = unicodedata.normalize("NFKD", text)
    ascii_text = normalised.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-")
    return cleaned.lower() or "tasarim"


def _default_output_dir() -> Path:
    base = get_storage_root() / "designs"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _extract_image_payload(response) -> Tuple[Optional[bytes], Optional[str]]:
    def _iter_parts(candidate) -> Tuple[Optional[str], Optional[str]]:
        content = getattr(candidate, "content", None)
        if content is not None:
            parts = getattr(content, "parts", None)
            if parts:
                for part in parts:
                    yield getattr(part, "mime_type", None), getattr(part, "data", None)
        if isinstance(candidate, dict):
            content_dict = candidate.get("content")
            if isinstance(content_dict, dict):
                for part in content_dict.get("parts", []) or []:
                    yield part.get("mime_type"), part.get("data")

    candidates = getattr(response, "candidates", None)
    if candidates:
        for candidate in candidates:
            for mime_type, data in _iter_parts(candidate):
                if not data:
                    continue
                mime = (mime_type or "").lower()
                if not mime.startswith("image/"):
                    continue
                try:
                    return base64.b64decode(data), mime
                except Exception as exc:  # pragma: no cover - runtime guard
                    raise DesignServiceUnavailable(f"Görsel verisi çözümlenemedi: {exc}") from exc

    raw = getattr(response, "_result", None)
    if isinstance(raw, dict):
        for candidate in raw.get("candidates", []) or []:
            content = candidate.get("content") or {}
            parts = content.get("parts", []) or []
            for part in parts:
                data = part.get("data")
                if not data:
                    continue
                mime = (part.get("mime_type") or "").lower()
                if not mime.startswith("image/"):
                    continue
                try:
                    return base64.b64decode(data), mime
                except Exception as exc:  # pragma: no cover - runtime guard
                    raise DesignServiceUnavailable(f"Görsel verisi çözümlenemedi: {exc}") from exc

    return None, None


def generate_logo(description: str, output_dir: Optional[str] = None, model_name: Optional[str] = None) -> Path:
    """Generate a logo concept using Gemini and save it to disk."""

    text = description.strip()
    if not text:
        raise DesignServiceUnavailable("Logo için bir açıklama vermelisiniz.")

    api_key = os.getenv("GEMINI_API_KEY")
    model_id = model_name or os.getenv("GEMINI_IMAGE_MODEL", "gemini-1.5-flash")
    model = _ensure_model(api_key, model_id)

    prompt = (
        "Profesyonel, yüksek çözünürlüklü bir logo tasarla. "
        "Temiz çizgiler, ölçeklenebilir vektör görünümü ve şeffaf arka plan hissi taşısın. "
        f"Açıklama: {text}."
    )

    try:
        response = model.generate_content(
            prompt,
            generation_config={"response_mime_type": "image/png"},
        )
    except Exception as exc:  # pragma: no cover - runtime guard
        raise DesignServiceUnavailable(f"Gemini görsel isteği başarısız oldu: {exc}") from exc

    image_bytes, mime_type = _extract_image_payload(response)
    if not image_bytes:
        raise DesignServiceUnavailable("Gemini'den görsel içeren bir yanıt alınamadı.")

    if output_dir:
        target_dir = Path(output_dir).expanduser()
        target_dir.mkdir(parents=True, exist_ok=True)
    else:
        target_dir = _default_output_dir()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _slugify(text)[:40]
    extension = mimetypes.guess_extension(mime_type or "image/png") or ".png"
    output_path = target_dir / f"{slug}_{timestamp}{extension}"

    output_path.write_bytes(image_bytes)
    LOGGER.info("Logo tasarımı kaydedildi: %s", output_path)
    return output_path


__all__ = ["DesignServiceUnavailable", "generate_logo"]

