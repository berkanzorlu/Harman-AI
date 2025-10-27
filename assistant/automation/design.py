"""Visual design helpers backed by OpenRouter generated concepts."""

from __future__ import annotations

import io
import json
import logging
import mimetypes
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from assistant.ai.openrouter_client import OpenRouterError, query_maverick
from assistant.ai.prompt import HARMAN_SYSTEM_PROMPT
from assistant.learning.knowledge import get_storage_root

try:  # pragma: no cover - optional dependency
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover - optional dependency
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore


LOGGER = logging.getLogger(__name__)


class DesignServiceUnavailable(RuntimeError):
    """Raised when the design helper cannot produce a logo."""


def _slugify(text: str) -> str:
    normalised = unicodedata.normalize("NFKD", text)
    ascii_text = normalised.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-")
    return cleaned.lower() or "tasarim"


def _default_output_dir() -> Path:
    base = get_storage_root() / "designs"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _render_logo_canvas(text: str, palette: List[str], subtitle: str) -> bytes:
    if Image is None or ImageDraw is None or ImageFont is None:
        raise DesignServiceUnavailable("Pillow kütüphanesi yüklü değil. `pip install pillow`.")

    width, height = 640, 640
    image = Image.new("RGB", (width, height), color="#0f172a")
    draw = ImageDraw.Draw(image)

    primary = palette[0] if palette else "#1f8ceb"
    secondary = palette[1] if len(palette) > 1 else primary

    for radius in range(320, 80, -40):
        fill = primary if radius % 80 == 0 else secondary
        draw.ellipse(
            [width / 2 - radius, height / 2 - radius, width / 2 + radius, height / 2 + radius],
            outline=fill,
            width=4,
        )

    if os.name == "nt":
        try:
            title_font = ImageFont.truetype("arial.ttf", 64)
            subtitle_font = ImageFont.truetype("arial.ttf", 28)
        except OSError:
            title_font = ImageFont.load_default()
            subtitle_font = ImageFont.load_default()
    else:
        title_font = ImageFont.load_default()
        subtitle_font = ImageFont.load_default()

    title_w, title_h = draw.textsize(text, font=title_font)
    draw.text(((width - title_w) / 2, height / 2 - title_h), text, font=title_font, fill="#ffffff")

    subtitle = subtitle.strip()
    if subtitle:
        sub_w, sub_h = draw.textsize(subtitle, font=subtitle_font)
        draw.text(((width - sub_w) / 2, height / 2 + 20), subtitle, font=subtitle_font, fill="#d0defb")

    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def generate_logo(description: str, output_dir: Optional[str] = None, model_name: Optional[str] = None) -> Path:
    """Generate a logo concept using OpenRouter-guided instructions."""

    text = description.strip()
    if not text:
        raise DesignServiceUnavailable("Logo için bir açıklama vermelisiniz.")

    system_prompt = (
        f"{HARMAN_SYSTEM_PROMPT}\n\n"
        "Sen bir logo tasarım asistanısın. Berkan'ın isteğine göre renk paleti ve kısa slogandan oluşan JSON üret."
    )
    user_prompt = (
        "JSON formatında yanıt ver. Şema:\n"
        "{\n"
        "  \"title\": \"logonun ana başlığı\",\n"
        "  \"subtitle\": \"kısa slogan\",\n"
        "  \"colors\": [\"#RRGGBB\", ...]\n"
        "}\n"
        f"Açıklama: {text}"
    )

    try:
        response = query_maverick(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )
    except OpenRouterError as exc:  # pragma: no cover - network guard
        raise DesignServiceUnavailable(str(exc)) from exc

    raw_text = ""
    choices = response.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        if isinstance(message, dict):
            raw_text = str(message.get("content") or "")

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError:
        LOGGER.warning("Logo tasarım yanıtı JSON formatında değil: %s", raw_text)
        payload = {}

    title = str(payload.get("title") or "Harman Logo")
    subtitle = str(payload.get("subtitle") or text)
    colors = payload.get("colors")
    palette: List[str] = []
    if isinstance(colors, list):
        for candidate in colors:
            if isinstance(candidate, str) and re.match(r"^#?[0-9a-fA-F]{6}$", candidate.strip()):
                palette.append(candidate if candidate.startswith("#") else f"#{candidate}")
    if not palette:
        palette = ["#1f8ceb", "#9c27b0", "#4caf50"]

    try:
        image_bytes = _render_logo_canvas(title, palette, subtitle)
    except DesignServiceUnavailable:
        raise
    except Exception as exc:  # pragma: no cover - runtime guard
        raise DesignServiceUnavailable(f"Logo çizimi sırasında hata oluştu: {exc}") from exc

    if output_dir:
        target_dir = Path(output_dir).expanduser()
        target_dir.mkdir(parents=True, exist_ok=True)
    else:
        target_dir = _default_output_dir()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _slugify(text)[:40]
    extension = mimetypes.guess_extension("image/png") or ".png"
    output_path = target_dir / f"{slug}_{timestamp}{extension}"

    output_path.write_bytes(image_bytes)
    LOGGER.info("Logo tasarımı kaydedildi: %s", output_path)
    return output_path


__all__ = ["DesignServiceUnavailable", "generate_logo"]
