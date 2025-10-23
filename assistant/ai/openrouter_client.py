"""Lightweight OpenRouter API client for Harman AI."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

import requests
from dotenv import load_dotenv

load_dotenv()

_ENV_API_KEY = os.getenv("OPENROUTER_API_KEY")


class OpenRouterError(RuntimeError):
    """Raised when the OpenRouter request fails."""


def _resolve_api_key() -> str:
    env_value = os.getenv("OPENROUTER_API_KEY")
    if env_value:
        return env_value
    if _ENV_API_KEY:
        return _ENV_API_KEY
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


__all__ = ["OpenRouterError", "query_maverick"]

