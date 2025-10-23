"""Configuration helpers for the Harman desktop UI."""
from __future__ import annotations

import json
import os
import platform
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict

from assistant.learning.knowledge import get_storage_root

DEFAULT_CONFIG: Dict[str, Any] = {
    "assistant_state": {
        "active": True,
        "listening_mode": True,
        "auto_learning": True,
        "microphone_ready": True,
        "speaker_ready": True,
        "recent_commands": [],
    },
    "features": {
        "command_manager": True,
        "file_management": True,
        "application_control": True,
        "web_automation": True,
        "spotify_integration": False,
        "media_controls": True,
        "input_control": True,
        "visual_design": True,
        "conversational_memory": True,
    },
    "premium": {
        "auto_self_improvement": False,
        "adaptive_personality": 1,
        "neural_logs": [],
        "license_active": False,
        "license_key": "",
    },
    "system_controls": {
        "volume": 50,
        "brightness": 50,
        "restart_delay_minutes": 5,
        "powershell_history": [],
    },
    "design": {
        "history": [],
        "last_preview": "",
    },
    "learning": {
        "conversation_history": [],
        "learned_command_count": 0,
        "exports": [],
    },
    "settings": {
        "theme": "Dark",
        "accent": "Neon",
        "voice_speed": 1.0,
        "voice_pitch": 1.0,
        "voice_tone": "Tanja Adelina",
        "openrouter_api_key": "",
        "tts_endpoint": "http://127.0.0.1:7860/",
    },
    "web_tools": {
        "recent_searches": [],
    },
}


class UIConfigManager:
    """Load and persist UI specific settings next to Harman's data."""

    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            base = self._default_base_dir()
            self.path = base / "config.json"
        else:
            self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data: Dict[str, Any] = {}
        self.reload()

    # ------------------------------------------------------------------
    @staticmethod
    def _default_base_dir() -> Path:
        if os.getenv("HARMAN_UI_HOME"):
            return Path(os.getenv("HARMAN_UI_HOME")).expanduser()
        system = platform.system().lower()
        if system == "windows":
            return Path(r"C:\harman")
        return get_storage_root()

    # ------------------------------------------------------------------
    @property
    def data(self) -> Dict[str, Any]:
        return self._data

    # ------------------------------------------------------------------
    def reload(self) -> None:
        if self.path.exists():
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
                merged = deepcopy(DEFAULT_CONFIG)
                self._deep_update(merged, payload)
                self._data = merged
                return
            except Exception:
                pass
        self._data = deepcopy(DEFAULT_CONFIG)
        self.save()

    # ------------------------------------------------------------------
    def save(self) -> None:
        serialisable = deepcopy(self._data)
        self.path.write_text(json.dumps(serialisable, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------
    def set_value(self, *keys: str, value: Any) -> None:
        if not keys:
            raise ValueError("At least one key is required")
        target = self._data
        for key in keys[:-1]:
            if key not in target or not isinstance(target[key], dict):
                target[key] = {}
            target = target[key]
        target[keys[-1]] = value
        self.save()

    def get_value(self, *keys: str, default: Any = None) -> Any:
        if not keys:
            return deepcopy(self._data)
        target: Any = self._data
        for key in keys:
            if not isinstance(target, dict) or key not in target:
                return default
            target = target[key]
        return deepcopy(target)

    # ------------------------------------------------------------------
    def append_unique(self, keys: tuple[str, ...], entry: Any, limit: int | None = None) -> None:
        current = self.get_value(*keys, default=[])
        if not isinstance(current, list):
            current = []
        if entry in current:
            current.remove(entry)
        current.insert(0, entry)
        if limit is not None:
            current = current[:limit]
        self.set_value(*keys, value=current)

    # ------------------------------------------------------------------
    def _deep_update(self, target: Dict[str, Any], source: Dict[str, Any]) -> None:
        for key, value in source.items():
            if isinstance(value, dict) and isinstance(target.get(key), dict):
                self._deep_update(target[key], value)
            else:
                target[key] = value


__all__ = ["UIConfigManager", "DEFAULT_CONFIG"]
