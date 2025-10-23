"""Core orchestration entry point for the Harman self-updating assistant.

This module is intentionally minimal and only coordinates configuration
loading, module discovery, and update workflows.  The goal is to keep the
core stable while allowing the updater and dynamically generated modules to
change safely over time.
"""
from __future__ import annotations

import importlib
import json
import logging
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, Iterable, Optional

from . import updater

_LOGGER = logging.getLogger(__name__)


class AssistantCore:
    """High-level façade that loads configuration and runtime modules.

    The core is intentionally lightweight so it can remain unchanged while the
    updater, generated modules, and voice interface evolve.  It understands how
    to load configuration, bootstrap the :class:`~assistant.core.updater.ModuleUpdater`,
    and expose a simple command-dispatch interface for the rest of the
    assistant.
    """

    def __init__(
        self,
        base_path: Optional[Path] = None,
        settings_path: Optional[Path] = None,
        storage_path: Optional[Path] = None,
    ) -> None:
        self.base_path = Path(base_path) if base_path else Path(__file__).resolve().parents[1]
        self.config_path = Path(settings_path) if settings_path else self.base_path / "config" / "settings.json"
        self.modules_path = self.base_path / "modules"
        self._settings: Dict[str, Any] = self._load_settings()

        configured_storage = self._settings.get("storage_path")
        if storage_path is not None:
            self.storage_path = Path(storage_path)
        elif isinstance(configured_storage, str) and configured_storage:
            self.storage_path = Path(configured_storage)
        else:
            self.storage_path = self.base_path / "harman_data"
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self._blocked_imports = set(self._settings.get("permissions", {}).get("blocked_imports", []))
        self._blocked_calls = set(self._settings.get("permissions", {}).get("blocked_calls", []))

        self.updater = updater.ModuleUpdater(
            module_dir=self.modules_path,
            settings=self._settings,
            storage_path=self.storage_path,
            blocked_imports=self._blocked_imports,
            blocked_calls=self._blocked_calls,
        )

        self._modules: Dict[str, ModuleType] = {}
        self.load_installed_modules()

    # ------------------------------------------------------------------
    # Configuration helpers
    # ------------------------------------------------------------------
    def _load_settings(self) -> Dict[str, Any]:
        if not self.config_path.exists():
            raise FileNotFoundError(f"Assistant settings not found at {self.config_path}")
        with self.config_path.open("r", encoding="utf-8") as config_file:
            settings = json.load(config_file)
        return settings

    @property
    def settings(self) -> Dict[str, Any]:
        return self._settings

    # ------------------------------------------------------------------
    # Module loading
    # ------------------------------------------------------------------
    def load_installed_modules(self) -> None:
        """Import all modules that already exist in ``assistant/modules``.

        This method can be called at startup or after a download to refresh the
        in-memory registry.  Modules are imported using ``importlib`` so that
        Python's standard module caching semantics apply.
        """

        self.modules_path.mkdir(parents=True, exist_ok=True)
        module_files = sorted(
            path
            for path in self.modules_path.glob("*.py")
            if path.name not in {"__init__.py"}
        )
        package_dirs = sorted(
            path
            for path in self.modules_path.iterdir()
            if path.is_dir() and (path / "__init__.py").exists()
        )
        discovered = len(module_files) + len(package_dirs)
        _LOGGER.debug("Discovered %d local module(s)", discovered)
        for module_file in module_files:
            module_name = module_file.stem
            self._modules[module_name] = self._load_module(module_name)
        for package in package_dirs:
            module_name = package.name
            self._modules[module_name] = self._load_module(module_name)

    def _load_module(self, module_name: str) -> ModuleType:
        package_name = f"assistant.modules.{module_name}"
        try:
            loaded = importlib.import_module(package_name)
            _LOGGER.info("Loaded module: %s", package_name)
            return loaded
        except Exception as exc:  # pragma: no cover - defensive logging
            _LOGGER.exception("Failed to load module %s: %s", package_name, exc)
            raise

    def reload_module(self, module_name: str) -> ModuleType:
        package_name = f"assistant.modules.{module_name}"
        if package_name not in sys.modules:
            return self._load_module(module_name)
        module_obj = importlib.reload(sys.modules[package_name])
        self._modules[module_name] = module_obj
        return module_obj

    @property
    def modules(self) -> Dict[str, ModuleType]:
        return dict(self._modules)

    # ------------------------------------------------------------------
    # Update + module generation integration
    # ------------------------------------------------------------------
    def check_for_remote_updates(self) -> Iterable[updater.ManifestEntry]:
        return self.updater.check_remote_updates()

    def apply_updates(self) -> None:
        updated = self.updater.apply_updates()
        for module_name in updated:
            self.reload_module(module_name)

    def generate_module(self, prompt: str, module_name: Optional[str] = None) -> Path:
        """Generate a brand-new module using the OpenRouter helper.

        Parameters
        ----------
        prompt:
            Natural-language description of the desired behaviour.
        module_name:
            Optional filename (without extension).  When omitted the generator
            will derive a safe snake_case name from the prompt.
        """

        from assistant import generate_module  # local import to keep core stable

        result = generate_module.ModuleGenerator(
            module_dir=self.modules_path,
            storage_path=self.storage_path,
            blocked_imports=self._blocked_imports,
            blocked_calls=self._blocked_calls,
            openrouter_api_key=self._settings.get("api_keys", {}).get("openrouter", ""),
        )
        module_path = result.create_module(prompt, suggested_name=module_name)
        self.reload_module(module_path.stem)
        return module_path

    # ------------------------------------------------------------------
    # Dispatch helpers
    # ------------------------------------------------------------------
    def dispatch(self, module_name: str, action: str, *args: Any, **kwargs: Any) -> Any:
        """Call ``action`` on ``module_name`` with runtime guards.

        This is the minimal surface area that the rest of the assistant uses to
        execute capabilities.  The method validates that the module exists and
        exposes the requested callable before executing it.
        """

        module = self._modules.get(module_name)
        if module is None:
            module = self.reload_module(module_name)
        target = getattr(module, action, None)
        if not callable(target):
            raise AttributeError(f"Module '{module_name}' does not expose callable '{action}'")
        _LOGGER.debug("Dispatching %s.%s", module_name, action)
        return target(*args, **kwargs)


__all__ = ["AssistantCore"]
