"""Persistent knowledge store to remember successful strategies."""

from __future__ import annotations

import json
import logging
import os
import platform
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Optional


LOGGER = logging.getLogger(__name__)


def _default_storage_dir() -> Path:
    """Return the default directory used to persist Harman's knowledge."""

    env_override = os.getenv("HARMAN_HOME")
    if env_override:
        return Path(env_override).expanduser()

    system = platform.system().lower()
    if system == "windows":
        return Path(os.getenv("HARMAN_WINDOWS_HOME", r"C:\\harman"))

    # Fallback for non-Windows environments: co-locate with the package root so
    # the files stay next to the installed assistant.
    return Path(__file__).resolve().parents[2] / "harman_data"


def get_storage_root() -> Path:
    """Ensure and return the directory used for Harman's persistent data."""

    base = _default_storage_dir()
    base.mkdir(parents=True, exist_ok=True)
    return base


@dataclass
class KnowledgeStore:
    """Simple JSON backed key/value store used to retain learnings."""

    storage_dir: Optional[Path] = None
    filename: str = "knowledge.json"
    _data: Dict[str, Dict[str, dict]] = field(default_factory=dict, init=False, repr=False)
    _path: Path = field(init=False, repr=False)

    def __post_init__(self) -> None:
        base = Path(self.storage_dir) if self.storage_dir else get_storage_root()
        if self.storage_dir:
            base.mkdir(parents=True, exist_ok=True)
        self._path = base / self.filename
        self._load()

    # ------------------------------------------------------------------
    def _load(self) -> None:
        if not self._path.exists():
            self._data = {}
            return
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                self._data = {
                    str(domain): {
                        str(key): value
                        for key, value in entries.items()
                        if isinstance(value, dict)
                    }
                    for domain, entries in payload.items()
                    if isinstance(entries, dict)
                }
            else:
                self._data = {}
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("Bilgi deposu okunamadı: %s", exc)
            self._data = {}

    def _save(self) -> None:
        try:
            self._path.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("Bilgi deposu yazılamadı: %s", exc)

    # ------------------------------------------------------------------
    def _domain(self, name: str) -> Dict[str, dict]:
        key = name.strip().lower()
        bucket = self._data.setdefault(key, {})
        return bucket

    def _normalise(self, key: str) -> str:
        return " ".join(key.strip().lower().split())

    def remember(self, domain: str, key: str, payload: dict) -> None:
        entry = dict(payload)
        entry.setdefault("updated", time.time())
        bucket = self._domain(domain)
        bucket[self._normalise(key)] = entry
        self._save()

    def recall(self, domain: str, key: str) -> Optional[dict]:
        bucket = self._domain(domain)
        return bucket.get(self._normalise(key))

    def items(self, domain: str) -> Dict[str, dict]:
        """Return a shallow copy of all entries stored for a domain."""

        bucket = self._domain(domain)
        return {key: dict(value) for key, value in bucket.items()}


@dataclass
class LearningManager:
    """High level helper that applies learnings to new commands."""

    store: KnowledgeStore

    def recall_application(self, name: str) -> Optional[str]:
        record = self.store.recall("application.launch", name)
        if record:
            return record.get("path") or None
        return None

    def remember_application(self, name: str, path: str) -> None:
        if not path:
            return
        self.store.remember("application.launch", name, {"path": path})

    def recall_process(self, name: str) -> Optional[str]:
        record = self.store.recall("application.terminate", name)
        if record:
            return record.get("image") or None
        return None

    def remember_process(self, name: str, image: str) -> None:
        if not image:
            return
        self.store.remember("application.terminate", name, {"image": image})

    def discover_application(self, name: str) -> Optional[str]:
        try:
            from assistant.automation.apps import find_application_candidates
        except ImportError:  # pragma: no cover - safety guard
            return None

        for candidate in find_application_candidates(name):
            resolved = str(candidate)
            self.remember_application(name, resolved)
            return resolved
        return None

    def recall_task(self, description: str) -> Optional[list[str]]:
        record = self.store.recall("tasks.macro", description)
        if not record:
            return None
        commands = record.get("commands")
        if isinstance(commands, list):
            return [str(command) for command in commands if isinstance(command, str) and command.strip()]
        return None

    def remember_task(self, description: str, commands: Iterable[str], notes: str = "") -> None:
        prepared = [str(command).strip() for command in commands if str(command).strip()]
        if not prepared:
            return
        payload = {"commands": prepared}
        if notes:
            payload["notes"] = notes
        self.store.remember("tasks.macro", description, payload)

