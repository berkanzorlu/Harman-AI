"""Utilities for creating new assistant modules using Gemini generated code."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Iterable, Optional

try:  # Optional import; the generator works even if the SDK is unavailable.
    import google.generativeai as genai
except Exception:  # pragma: no cover - optional dependency guard
    genai = None  # type: ignore[assignment]

from assistant.core.updater import UpdateError, validate_module_source

_LOGGER = logging.getLogger(__name__)

_DEFAULT_MODEL = "gemini-1.5-flash"


class ModuleGenerator:
    """Generate and persist new modules from natural-language prompts."""

    def __init__(
        self,
        module_dir: Path,
        storage_path: Path,
        blocked_imports: Iterable[str],
        blocked_calls: Iterable[str],
        gemini_api_key: str = "",
    ) -> None:
        self.module_dir = Path(module_dir)
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.blocked_imports = set(blocked_imports)
        self.blocked_calls = set(blocked_calls)
        self.gemini_api_key = gemini_api_key.strip()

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
    # Internal helpers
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
        if not self.gemini_api_key:
            raise UpdateError("Gemini API key is not configured; cannot generate module")
        if genai is None:
            raise UpdateError("google-generativeai package is not installed")
        genai.configure(api_key=self.gemini_api_key)
        system_prompt = (
            "You are an assistant that writes secure Python modules for a voice-controlled "
            "desktop assistant. The module must expose clearly named functions and "
            "avoid using prohibited imports such as os or subprocess."
        )
        user_prompt = (
            f"Create a Python module named '{module_name}' that fulfils the following request:\n"
            f"{description}\n"
            "Return only Python code that defines functions without additional commentary."
        )
        model = genai.GenerativeModel(_DEFAULT_MODEL)
        response = model.generate_content([system_prompt, user_prompt])
        if not response or not response.text:
            raise UpdateError("Gemini did not return any code")
        code = self._extract_code(response.text)
        if not code:
            raise UpdateError("Unable to parse Python code from Gemini response")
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
