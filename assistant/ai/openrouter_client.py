"""Lightweight OpenRouter API client for Harman AI."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from dotenv import load_dotenv

load_dotenv()

_ENV_API_KEY = os.getenv("OPENROUTER_API_KEY")
_CONFIG_API_KEY: Optional[str] = None
_RUNTIME_API_KEY: Optional[str] = None


class OpenRouterError(RuntimeError):
    """Raised when the OpenRouter request fails."""


def _load_configured_api_key() -> Optional[str]:
    """Attempt to locate an OpenRouter key from Harman's configuration files."""

    global _CONFIG_API_KEY
    if _CONFIG_API_KEY is not None:
        return _CONFIG_API_KEY or None

    candidates: list[str] = []

    # 1) Desktop UI configuration (C:\harman\config.json by default)
    try:  # pragma: no cover - runtime dependency
        from assistant.ui.config_manager import UIConfigManager

        manager = UIConfigManager()
        value = manager.get_value("settings", "openrouter_api_key", default="")
        if isinstance(value, str) and value.strip():
            candidates.append(value.strip())
    except Exception:
        # Config manager is optional when the UI has never been launched.
        pass

    # 2) Assistant package configuration (assistant/config/settings.json)
    config_path = Path(__file__).resolve().parents[1] / "config" / "settings.json"
    if config_path.exists():
        try:
            payload = json.loads(config_path.read_text(encoding="utf-8"))
            api_key = payload.get("api_keys", {}).get("openrouter", "")
            if isinstance(api_key, str) and api_key.strip():
                candidates.append(api_key.strip())
        except Exception:
            pass

    # 3) Harman data directory fallback (C:\harman\config.json)
    harman_home = os.getenv("HARMAN_HOME")
    if harman_home:
        user_config = Path(harman_home).expanduser() / "config.json"
        if user_config.exists():
            try:
                payload = json.loads(user_config.read_text(encoding="utf-8"))
                section = payload.get("settings", {}) if isinstance(payload, dict) else {}
                if isinstance(section, dict):
                    api_key = section.get("openrouter_api_key", "")
                    if isinstance(api_key, str) and api_key.strip():
                        candidates.append(api_key.strip())
            except Exception:
                pass

    for candidate in candidates:
        if candidate:
            _CONFIG_API_KEY = candidate
            return _CONFIG_API_KEY

    _CONFIG_API_KEY = ""
    return None


def set_runtime_api_key(value: Optional[str]) -> None:
    """Register a runtime supplied OpenRouter key.

    When the developer portal provides a key we cache it here so subsequent
    planner invocations reuse the same credential without requiring the user to
    export environment variables manually.
    """

    global _RUNTIME_API_KEY
    _RUNTIME_API_KEY = value.strip() if isinstance(value, str) and value.strip() else None


def _resolve_api_key() -> str:
    if _RUNTIME_API_KEY:
        return _RUNTIME_API_KEY

    env_value = os.getenv("OPENROUTER_API_KEY", "").strip()
    if env_value:
        return env_value

    if _ENV_API_KEY:
        return _ENV_API_KEY

    config_value = _load_configured_api_key()
    if config_value:
        os.environ.setdefault("OPENROUTER_API_KEY", config_value)
        return config_value

    raise OpenRouterError("OPENROUTER_API_KEY ortam değişkeni tanımlanmadı.")


def query_maverick(messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Send a chat completion request to the Maverick model."""

    api_key = _resolve_api_key()

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://harman.ai",
        "X-Title": "Harman AI",
    }
    data = {
        "model": "meta-llama/llama-4-maverick:free",
        "messages": messages,
    }
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers=headers,
        data=json.dumps(data),
        timeout=30,
    )
    if response.status_code >= 400:
        raise OpenRouterError(
            f"OpenRouter isteği başarısız oldu: {response.status_code} {response.text}"
        )
    return response.json()


__all__ = ["OpenRouterError", "query_maverick", "set_runtime_api_key"]

