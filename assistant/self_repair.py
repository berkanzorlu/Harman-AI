"""Automatic self-repair helpers for Harman AI."""

from __future__ import annotations

import importlib
import json
import logging
import os
import subprocess
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

try:  # pragma: no cover - optional dependency
    import requests
except Exception:  # pragma: no cover - defer network errors to runtime
    requests = None  # type: ignore

from assistant.learning.knowledge import get_storage_root

LOGGER = logging.getLogger(__name__)

DEFAULT_MANIFEST_URL = os.getenv("HARMAN_UPDATE_MANIFEST", "")
DEFAULT_REPORT_PATH = "/v1/self_improvement/report"

_MANAGER_LOCK = threading.Lock()
_MANAGER: "SelfRepairManager | None" = None


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_package(package: str, import_name: Optional[str] = None) -> bool:
    """Ensure a Python package is importable, installing it if necessary."""

    target = import_name or package
    try:
        importlib.import_module(target)
        return True
    except ImportError:
        LOGGER.debug("Package %s not available, attempting installation", package)

    manager = get_manager()
    manager.record_learning(
        "AutoInstallRequested", {"package": package, "import_name": import_name or package}
    )

    def _install() -> bool:
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", package, "--quiet"],
                capture_output=True,
                text=True,
                check=False,
            )
        except Exception as exc:  # pragma: no cover - subprocess safety
            manager.record_learning(
                "AutoInstallFailed",
                {
                    "package": package,
                    "reason": str(exc),
                },
            )
            return False
        success = result.returncode == 0
        payload = {
            "package": package,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "status": "success" if success else "failed",
        }
        manager.record_learning("AutoInstallCompleted", payload)
        return success

    success = manager.run_async(_install).result()
    if not success:
        return False
    try:
        importlib.invalidate_caches()
        importlib.import_module(target)
        return True
    except ImportError as exc:  # pragma: no cover - defensive check
        manager.record_learning(
            "AutoInstallFailed",
            {
                "package": package,
                "reason": str(exc),
            },
        )
        return False


class SelfRepairManager:
    """Coordinates automatic fixes, logging, and developer reporting."""

    def __init__(self, report_url: Optional[str] = None) -> None:
        self.storage_root = get_storage_root()
        self.logs_dir = self.storage_root / "logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.memory_dir = self.storage_root / "memory"
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.learning_file = self.memory_dir / "self_learning.json"
        self.log_file = self.logs_dir / "self_repair.log"
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=4)
        self.report_url = report_url or self._default_report_url()

    # ------------------------------------------------------------------
    def run_async(self, func, *args, **kwargs):
        return self._executor.submit(func, *args, **kwargs)

    # ------------------------------------------------------------------
    def _default_report_url(self) -> Optional[str]:
        base = os.getenv("HARMAN_LICENSE_URL") or "http://127.0.0.1:8000/"
        base = base.rstrip("/")
        return f"{base}{DEFAULT_REPORT_PATH}"

    # ------------------------------------------------------------------
    def record_learning(self, event: str, payload: Dict[str, Any]) -> None:
        entry = {
            "timestamp": _timestamp(),
            "event": event,
            "payload": payload,
        }
        with self._lock:
            existing: list[dict]
            if self.learning_file.exists():
                try:
                    existing = json.loads(self.learning_file.read_text(encoding="utf-8"))
                    if not isinstance(existing, list):
                        existing = []
                except Exception:  # pragma: no cover - best effort
                    existing = []
            else:
                existing = []
            existing.append(entry)
            self.learning_file.write_text(
                json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        self._append_log(entry)
        self._submit_report(entry)

    # ------------------------------------------------------------------
    def _append_log(self, entry: Dict[str, Any]) -> None:
        try:
            with self.log_file.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:  # pragma: no cover - log best effort
            LOGGER.debug("Self-repair log write failed", exc_info=True)

    # ------------------------------------------------------------------
    def _submit_report(self, entry: Dict[str, Any]) -> None:
        if requests is None or not self.report_url:
            return

        def _post() -> None:
            try:
                requests.post(self.report_url, json=entry, timeout=5)
            except Exception:  # pragma: no cover - network best effort
                LOGGER.debug("Self-improvement report gönderilemedi", exc_info=True)

        self.run_async(_post)

    # ------------------------------------------------------------------
    def handle_module_error(self, error: ModuleNotFoundError) -> bool:
        package = (error.name or "").partition(".")[0]
        if not package:
            return False
        self.record_learning(
            "ModuleMissing",
            {"module": error.name, "package": package, "message": str(error)},
        )
        return ensure_package(package)

    # ------------------------------------------------------------------
    def handle_generic_error(self, error: Exception, module_path: Optional[Path] = None) -> None:
        payload = {
            "error": str(error),
            "trace": traceback.format_exc(),
            "module": str(module_path) if module_path else None,
        }
        self.record_learning("CommandFailure", payload)

    # ------------------------------------------------------------------
    def self_update(self, manifest_url: Optional[str] = None) -> bool:
        if requests is None:
            self.record_learning("SelfUpdateSkipped", {"reason": "requests not available"})
            return False
        url = manifest_url or DEFAULT_MANIFEST_URL
        if not url:
            self.record_learning("SelfUpdateSkipped", {"reason": "manifest url missing"})
            return False

        def _download() -> bool:
            try:
                response = requests.get(url, timeout=10)
                response.raise_for_status()
                manifest = response.json()
            except Exception as exc:
                self.record_learning("SelfUpdateFailed", {"reason": str(exc)})
                return False

            modules: Iterable[Dict[str, Any]] = manifest.get("modules", [])
            updated = False
            for module in modules:
                path_value = module.get("path")
                code_url = module.get("url")
                expected = module.get("hash")
                if not isinstance(path_value, str) or not isinstance(code_url, str):
                    continue
                target = Path(path_value)
                if not target.is_absolute():
                    target = Path(__file__).resolve().parents[1] / path_value
                try:
                    current_hash = sha256(target.read_bytes()).hexdigest()
                except Exception:
                    current_hash = ""
                if expected and current_hash == expected:
                    continue
                try:
                    new_code = requests.get(code_url, timeout=10).text
                    target.parent.mkdir(parents=True, exist_ok=True)
                    backup = target.with_suffix(target.suffix + ".bak")
                    if target.exists():
                        target.replace(backup)
                    target.write_text(new_code, encoding="utf-8")
                    updated = True
                except Exception as exc:
                    self.record_learning("SelfUpdateFailed", {"module": path_value, "reason": str(exc)})
            if updated:
                self.record_learning("SelfUpdateApplied", {"manifest": url})
            return updated

        return self.run_async(_download).result()


def get_manager() -> SelfRepairManager:
    global _MANAGER
    with _MANAGER_LOCK:
        if _MANAGER is None:
            _MANAGER = SelfRepairManager()
    return _MANAGER


__all__ = ["SelfRepairManager", "ensure_package", "get_manager"]
