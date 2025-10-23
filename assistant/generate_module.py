"""Utilities for creating new assistant modules using OpenRouter generated code."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Iterable, Optional

from assistant.ai.openrouter_client import OpenRouterError, query_maverick
from assistant.ai.prompt import HARMAN_SYSTEM_PROMPT
from assistant.core.updater import UpdateError, validate_module_source

_LOGGER = logging.getLogger(__name__)


class ModuleGenerator:
    """Generate and persist new modules from natural-language prompts."""

    def __init__(
        self,
        module_dir: Path,
        storage_path: Path,
        blocked_imports: Iterable[str],
        blocked_calls: Iterable[str],
        openrouter_api_key: str = "",
    ) -> None:
        self.module_dir = Path(module_dir)
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.blocked_imports = set(blocked_imports)
        self.blocked_calls = set(blocked_calls)
        if openrouter_api_key:
            os.environ.setdefault("OPENROUTER_API_KEY", openrouter_api_key)

    def create_module(self, description: str, suggested_name: Optional[str] = None) -> Path:
        module_name = self._determine_name(description, suggested_name)
        source = self._generate_code(description, module_name)
        validate_module_source(source, self.blocked_imports, self.blocked_calls)
        self._syntax_check(source)
        module_path = self.module_dir / f"{module_name}.py"
        module_path.write_text(source, encoding="utf-8")
        _LOGGER.info("Generated module saved to %s", module_path)
        self._record_metadata(module_name, description)
        return module_path

    # ------------------------------------------------------------------
    def _determine_name(self, description: str, suggested_name: Optional[str]) -> str:
        if suggested_name:
            return self._sanitize_name(suggested_name)
        snippet = description.strip().splitlines()[0][:48]
        fallback = "generated_module"
        if not snippet:
            return fallback
        slug = re.sub(r"[^a-z0-9_]+", "_", snippet.lower())
        slug = re.sub(r"_+", "_", slug).strip("_")
        return slug or fallback

    def _sanitize_name(self, value: str) -> str:
        slug = re.sub(r"[^a-z0-9_]+", "_", value.lower())
        slug = re.sub(r"_+", "_", slug).strip("_")
        if not slug:
            raise ValueError("Module name cannot be empty after sanitisation")
        return slug

    def _generate_code(self, description: str, module_name: str) -> str:
        system_prompt = (
            f"{HARMAN_SYSTEM_PROMPT}\n\n"
            "Sen Harman AI'nin güvenlik öncelikli Python modül üreticisisin. "
            "Tehlikeli importları (os, subprocess, eval, exec) kullanma ve sadece fonksiyon tanımlarını döndür."
        )
        user_prompt = (
            f"Modül adı: {module_name}.\n"
            f"İş tanımı: {description}\n"
            "Güvenli Python kodu üret ve sadece kod bloğu olarak yanıt ver."
        )
        try:
            payload = query_maverick(
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ]
            )
        except OpenRouterError as exc:  # pragma: no cover - network guard
            raise UpdateError(str(exc)) from exc

        raw_text = ""
        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(message, dict):
                raw_text = str(message.get("content") or "")

        code = self._extract_code(raw_text)
        if not code:
            raise UpdateError("OpenRouter geçerli bir Python kodu döndürmedi")
        return code

    def _extract_code(self, raw: str) -> str:
        fenced = re.findall(r"```python\s*(.*?)```", raw, flags=re.DOTALL)
        if fenced:
            return fenced[0].strip()
        return raw.strip()

    def _syntax_check(self, source: str) -> None:
        try:
            compile(source, "generated_module", "exec")
        except SyntaxError as exc:  # pragma: no cover - validation guard
            raise UpdateError(f"Generated module failed syntax check: {exc}") from exc

    def _record_metadata(self, module_name: str, description: str) -> None:
        metadata_path = self.storage_path / "generated_modules.json"
        payload = []
        if metadata_path.exists():
            try:
                payload = json.loads(metadata_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:  # pragma: no cover - corrupted file guard
                payload = []
        payload.append({"module": module_name, "description": description})
        metadata_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


__all__ = ["ModuleGenerator"]
