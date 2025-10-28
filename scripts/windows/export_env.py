"""Emit environment variables derived from Harman configuration files.

The helper loads both the bundled assistant configuration and any user level
override that lives under ``%HARMAN_HOME%``.  Detected API keys and license
settings are written to ``stdout`` in ``KEY=VALUE`` format so the caller can
import them into the active shell without worrying about quoting issues.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Dict, Iterable


def _load_json(path: Path) -> Dict[str, object]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _iter_paths(script_dir: Path) -> Iterable[Path]:
    yield script_dir / "assistant" / "config" / "settings.json"
    harman_home = os.getenv("HARMAN_HOME") or r"C:\\harman"
    yield Path(harman_home).expanduser() / "config.json"


def _coalesce(values: Iterable[str | None]) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _emit_env(pairs: Dict[str, str]) -> None:
    for key, value in pairs.items():
        print(f"{key}={value}")


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        script_dir = Path(argv[1]).resolve()
    else:
        script_dir = Path(__file__).resolve().parents[2]

    discovered: Dict[str, str] = {}

    for candidate in _iter_paths(script_dir):
        payload = _load_json(candidate)
        if not payload:
            continue

        api_section = payload.get("api_keys")
        if isinstance(api_section, dict):
            for key_name, env_name in (
                ("openrouter", "OPENROUTER_API_KEY"),
                ("gemini", "GEMINI_API_KEY"),
            ):
                value = api_section.get(key_name)
                if isinstance(value, str) and value.strip():
                    discovered[env_name] = value.strip()

        settings_section = payload.get("settings")
        if isinstance(settings_section, dict):
            nested_api = settings_section.get("api_keys")
            if isinstance(nested_api, dict):
                for key_name, env_name in (
                    ("openrouter_api_key", "OPENROUTER_API_KEY"),
                    ("gemini_api_key", "GEMINI_API_KEY"),
                ):
                    value = nested_api.get(key_name)
                    if isinstance(value, str) and value.strip():
                        discovered[env_name] = value.strip()

            license_url = settings_section.get("license_server_url")
            if isinstance(license_url, str) and license_url.strip():
                discovered["HARMAN_LICENSE_URL"] = license_url.strip()

        license_block = payload.get("license")
        if isinstance(license_block, dict):
            license_url = _coalesce(
                (
                    license_block.get("server_url"),
                    license_block.get("url"),
                )
            )
            if license_url:
                discovered["HARMAN_LICENSE_URL"] = license_url

    if discovered:
        _emit_env(discovered)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
