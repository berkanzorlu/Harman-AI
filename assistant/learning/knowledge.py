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

try:  # pragma: no cover - optional dependency
    from client.assistant.memory import MemoryClient
except Exception:  # pragma: no cover - optional dependency
    MemoryClient = None  # type: ignore


LOGGER = logging.getLogger(__name__)

DEFAULT_LICENSE_URL = "http://127.0.0.1:8000/"
LICENSE_STATE_FILE = "license.json"
REMOTE_KEY_SEPARATOR = "::"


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
    _license_path: Path = field(init=False, repr=False)
    _license_state: Dict[str, object] = field(default_factory=dict, init=False, repr=False)
    _license_mtime: Optional[float] = field(default=None, init=False, repr=False)
    _remote_client: Optional[MemoryClient] = field(default=None, init=False, repr=False)
    _remote_enabled: bool = field(default=False, init=False, repr=False)
    _remote_user_id: Optional[int] = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        base = Path(self.storage_dir) if self.storage_dir else get_storage_root()
        if self.storage_dir:
            base.mkdir(parents=True, exist_ok=True)
        self._path = base / self.filename
        self._license_path = base / LICENSE_STATE_FILE
        self._load()
        self._initialise_remote()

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
    def _initialise_remote(self) -> None:
        self._ensure_remote_client()

    def _ensure_remote_client(self) -> bool:
        if self._remote_client is not None and self._remote_enabled:
            return True

        client = self._create_remote_client()
        if client is None:
            return False

        self._remote_client = client
        self._remote_enabled = True
        self._sync_remote_cache()
        return self._remote_enabled

    def _create_remote_client(self) -> Optional[MemoryClient]:
        if MemoryClient is None:
            return None

        server_url = self._resolve_server_url()
        if not server_url:
            return None

        def _jwt_provider() -> str:
            state = self._refresh_license_state()
            token = str(state.get("jwt") or "").strip()
            if not token:
                raise RuntimeError("license jwt missing")
            return token

        state = self._refresh_license_state()
        token = state.get("jwt")
        if not token:
            return None

        try:
            client = MemoryClient(base_url=server_url, jwt_provider=_jwt_provider)
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("Uzak hafıza istemcisi oluşturulamadı: %s", exc)
            return None
        return client

    def _resolve_server_url(self) -> Optional[str]:
        env_override = os.getenv("HARMAN_LICENSE_URL")
        if env_override:
            return env_override.strip()

        config_path = Path(__file__).resolve().parents[1] / "config" / "settings.json"
        try:
            if config_path.exists():
                payload = json.loads(config_path.read_text(encoding="utf-8"))
                license_section = payload.get("license")
                if isinstance(license_section, dict):
                    url = license_section.get("server_url")
                    if isinstance(url, str) and url.strip():
                        return url.strip()
        except Exception:  # pragma: no cover - config best effort
            pass
        return DEFAULT_LICENSE_URL

    def _refresh_license_state(self) -> Dict[str, object]:
        try:
            if not self._license_path.exists():
                self._license_state = {}
                self._license_mtime = None
                self._remote_user_id = None
                return self._license_state

            mtime = self._license_path.stat().st_mtime
            if self._license_mtime is not None and self._license_mtime == mtime:
                return self._license_state

            data = json.loads(self._license_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
            mtime = None
        self._license_state = data  # type: ignore[assignment]
        self._license_mtime = mtime
        profile = data.get("user_profile") if isinstance(data, dict) else None
        if isinstance(profile, dict):
            user_id = profile.get("id")
            self._remote_user_id = int(user_id) if isinstance(user_id, int) else None
        else:
            self._remote_user_id = None
        return self._license_state

    def _sync_remote_cache(self) -> None:
        if not self._remote_client:
            return
        try:
            response = self._remote_client.query(scope="USER", limit=500)
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("Uzak hafıza sorgulanamadı: %s", exc)
            self._remote_enabled = False
            return

        items = response.get("items", []) if isinstance(response, dict) else []
        changed = False
        for item in items:
            if not isinstance(item, dict):
                continue
            remote_key = item.get("key")
            if not isinstance(remote_key, str) or REMOTE_KEY_SEPARATOR not in remote_key:
                continue
            domain, normalised = remote_key.split(REMOTE_KEY_SEPARATOR, 1)
            value = item.get("value")
            if isinstance(value, dict) and "payload" in value:
                payload = value.get("payload")
            else:
                payload = value
            if not isinstance(payload, dict):
                continue
            bucket = self._domain(domain)
            bucket[normalised] = dict(payload)
            changed = True

        if changed:
            self._save()

    def _remote_upsert(self, domain: str, key: str, payload: dict) -> None:
        if not self._ensure_remote_client():
            return
        remote_key = f"{domain}{REMOTE_KEY_SEPARATOR}{self._normalise(key)}"
        tags = [domain]
        if self._remote_user_id is not None:
            tags.append(f"user:{self._remote_user_id}")
        item_payload = {
            "scope": "USER",
            "key": remote_key,
            "value": {
                "payload": payload,
                "domain": domain,
                "original_key": key,
            },
            "tags": tags,
            "visibility": "PRIVATE",
            "source": "agent",
        }
        try:
            self._remote_client.upsert([item_payload])
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("Uzak hafıza güncellemesi başarısız: %s", exc)
            self._remote_enabled = False

    def refresh_remote(self) -> bool:
        """Public helper used to re-attempt remote memory sync after licensing."""

        return self._ensure_remote_client()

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
        normalised = self._normalise(key)
        bucket[normalised] = entry
        self._save()
        self._remote_upsert(domain, key, entry)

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

