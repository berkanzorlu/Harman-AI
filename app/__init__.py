"""Top-level adapter package for the FastAPI backend.

This module allows commands such as ``uvicorn app.main:app`` to work no
matter whether they are executed from the repository root or within the
``server`` directory.  It simply exposes the existing implementation that
resides under ``server/app`` by forwarding the package path.
"""

from __future__ import annotations

from importlib import import_module
from pathlib import Path

# Map the package search path for ``app`` to the actual implementation that
# lives inside ``server/app``.  This means all submodules (``app.main``,
# ``app.api.v1`` etc.) remain importable without duplicating code.
_SERVER_APP_PATH = Path(__file__).resolve().parent.parent / "server" / "app"
__path__ = [str(_SERVER_APP_PATH.resolve())]

# Re-export any public attributes that the underlying package declares so the
# behaviour is identical to importing ``server.app`` directly.
_server_app_pkg = import_module("server.app")
__all__ = getattr(_server_app_pkg, "__all__", [])


def __getattr__(name: str):  # pragma: no cover - simple attribute proxy
    return getattr(_server_app_pkg, name)


def __dir__():  # pragma: no cover - cosmetic helper
    return sorted(set(__all__) | set(dir(_server_app_pkg)))
