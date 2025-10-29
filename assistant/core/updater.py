"""Module update and validation utilities.

This module provides controlled downloading and loading of assistant modules.
It validates dynamically obtained code, writes it into the modules directory,
optionally compiles it inside a subprocess-based sandbox, and reloads the Python
module in-process once it is deemed safe.
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import json
import logging
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

__all__ = [
    "ManifestEntry",
    "ModuleUpdater",
    "SecurityViolation",
    "UpdateError",
    "validate_module_source",
]

_LOGGER = logging.getLogger(__name__)

DEFAULT_BLOCKED_IMPORTS = {"os", "subprocess"}
DEFAULT_BLOCKED_CALLS = {"eval", "exec"}


class UpdateError(RuntimeError):
    """Raised when a module cannot be updated or written."""


class SecurityViolation(UpdateError):
    """Raised when a candidate module violates security policies."""


@dataclass(frozen=True)
class ManifestEntry:
    """Representation of a downloadable module entry."""

    name: str
    version: str
    url: str
    checksum: Optional[str] = None


def validate_module_source(
    source: str,
    blocked_imports: Sequence[str] | None = None,
    blocked_calls: Sequence[str] | None = None,
) -> ast.AST:
    """Validate module code and raise :class:`SecurityViolation` on issues."""

    blocked_imports = set(blocked_imports or DEFAULT_BLOCKED_IMPORTS)
    blocked_calls = set(blocked_calls or DEFAULT_BLOCKED_CALLS)

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:  # pragma: no cover - validation guard
        raise UpdateError(f"Generated module contains syntax errors: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = (alias.name or "").split(".")[0]
                if root in blocked_imports:
                    raise SecurityViolation(f"Import of '{root}' is not permitted")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in blocked_imports:
                raise SecurityViolation(f"Import from '{root}' is not permitted")
        elif isinstance(node, ast.Call):
            call_name = _resolve_name(node.func)
            if call_name and call_name in blocked_calls:
                raise SecurityViolation(f"Call to '{call_name}' is not permitted")
    return tree


def _resolve_name(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


class _Sandbox:
    """Utility class that optionally compiles code in a subprocess."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled

    def verify(self, source: str) -> None:
        if not self.enabled:
            return
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as handle:
            handle.write(source)
            temp_path = Path(handle.name)
        try:
            import subprocess

            _LOGGER.debug("Sandbox compiling %s", temp_path)
            completed = subprocess.run(
                [sys.executable, "-m", "py_compile", str(temp_path)],
                capture_output=True,
                text=True,
                check=False,
            )
        finally:
            try:
                temp_path.unlink(missing_ok=True)
            except Exception:  # pragma: no cover - cleanup guard
                _LOGGER.debug("Failed to remove temporary sandbox file: %s", temp_path)
        if completed.returncode != 0:
            raise UpdateError(f"Sandbox compilation failed: {completed.stderr.strip()}")


class ModuleUpdater:
    """Manage remote module updates and dynamic loading."""

    def __init__(
        self,
        module_dir: Path,
        settings: Dict[str, object],
        storage_path: Path,
        blocked_imports: Iterable[str] | None = None,
        blocked_calls: Iterable[str] | None = None,
    ) -> None:
        self.module_dir = Path(module_dir)
        self.module_dir.mkdir(parents=True, exist_ok=True)
        self.storage_path = Path(storage_path)
        self.settings = settings
        repo_settings = settings.get("module_repository", {}) if isinstance(settings, dict) else {}
        self.manifest_url: Optional[str] = None
        if isinstance(repo_settings, dict):
            self.manifest_url = repo_settings.get("manifest_url")  # type: ignore[assignment]
        sandbox_settings = settings.get("sandbox", {}) if isinstance(settings, dict) else {}
        sandbox_enabled = True
        if isinstance(sandbox_settings, dict):
            sandbox_enabled = bool(sandbox_settings.get("enabled", True))
        self.sandbox = _Sandbox(enabled=sandbox_enabled)
        self.blocked_imports = set(blocked_imports or DEFAULT_BLOCKED_IMPORTS)
        self.blocked_calls = set(blocked_calls or DEFAULT_BLOCKED_CALLS)
        self.versions_path = self.storage_path / "module_versions.json"
        self.versions: Dict[str, str] = self._load_versions()
        self.allowed_modules = self._load_allowed_modules()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def check_remote_updates(self) -> List[ManifestEntry]:
        if not self.manifest_url:
            _LOGGER.debug("No manifest URL configured")
            return []
        data = self._load_manifest_data()
        if not data:
            return []

        entries: List[ManifestEntry] = []
        for item in data.get("modules", []):
            try:
                entry = ManifestEntry(
                    name=item["name"],
                    version=item["version"],
                    url=item["url"],
                    checksum=item.get("checksum"),
                )
            except KeyError as exc:
                _LOGGER.debug("Skipping invalid manifest entry: missing %s", exc)
                continue
            if not self._is_module_allowed(entry.name):
                _LOGGER.info("Skipping %s; module not permitted by settings", entry.name)
                continue
            entries.append(entry)
        return entries

    def apply_updates(self) -> List[str]:
        updated: List[str] = []
        for entry in self.check_remote_updates():
            current_version = self.versions.get(entry.name)
            if current_version == entry.version:
                _LOGGER.debug("Module %s already at version %s", entry.name, entry.version)
                continue
            source = self._download(entry)
            self._write_module(entry.name, source)
            self.versions[entry.name] = entry.version
            updated.append(entry.name)
        if updated:
            self._save_versions()
        return updated

    def load_module(self, module_name: str):
        package_name = f"assistant.modules.{module_name}"
        return importlib.import_module(package_name)

    def reload_module(self, module_name: str):
        package_name = f"assistant.modules.{module_name}"
        if package_name in sys.modules:
            return importlib.reload(sys.modules[package_name])
        return self.load_module(module_name)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _download(self, entry: ManifestEntry) -> str:
        _LOGGER.info("Downloading module %s from %s", entry.name, entry.url)
        payload = self._read_remote_bytes(entry.url)

        if entry.checksum:
            digest = hashlib.sha256(payload).hexdigest()
            if digest != entry.checksum:
                raise UpdateError(
                    f"Checksum mismatch for {entry.name}: expected {entry.checksum} got {digest}"
                )
        source = payload.decode("utf-8")
        validate_module_source(source, self.blocked_imports, self.blocked_calls)
        self.sandbox.verify(source)
        return source

    def _write_module(self, module_name: str, source: str) -> Path:
        target_path = self.module_dir / f"{module_name}.py"
        target_path.write_text(source, encoding="utf-8")
        _LOGGER.info("Wrote module %s", target_path)
        return target_path

    def _load_versions(self) -> Dict[str, str]:
        if not self.versions_path.exists():
            return {}
        try:
            with self.versions_path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except Exception:  # pragma: no cover - corrupted file guard
            _LOGGER.warning("Unable to read %s; starting with empty versions", self.versions_path)
            return {}

    def _save_versions(self) -> None:
        with self.versions_path.open("w", encoding="utf-8") as handle:
            json.dump(self.versions, handle, indent=2)

    def _load_allowed_modules(self) -> Dict[str, bool]:
        permissions = self.settings.get("module_permissions", {})
        allowed: Dict[str, bool] = {}
        if isinstance(permissions, dict):
            for name, info in permissions.items():
                if isinstance(info, dict):
                    allowed[name] = bool(info.get("enabled", True))
                elif isinstance(info, bool):
                    allowed[name] = info
        return allowed

    def _is_module_allowed(self, module_name: str) -> bool:
        if not self.allowed_modules:
            return True
        return self.allowed_modules.get(module_name, False)

    def _load_manifest_data(self) -> Dict[str, object]:
        if not self.manifest_url:
            return {}
        location = self.manifest_url
        try:
            if location.startswith(("http://", "https://")):
                with urllib.request.urlopen(location) as response:
                    return json.loads(response.read().decode("utf-8"))
            path = Path(location)
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
        except (urllib.error.URLError, json.JSONDecodeError, OSError) as exc:
            _LOGGER.warning("Unable to load manifest from %s: %s", location, exc)
        return {}

    def _read_remote_bytes(self, url: str) -> bytes:
        if url.startswith(("http://", "https://")):
            try:
                with urllib.request.urlopen(url) as response:
                    return response.read()
            except urllib.error.URLError as exc:
                raise UpdateError(f"Unable to download module from {url}: {exc}") from exc
        path = Path(url)
        if path.exists():
            return path.read_bytes()
        raise UpdateError(f"Unsupported module URL: {url}")
