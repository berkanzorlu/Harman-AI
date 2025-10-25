"""Workspace for Harman to persist and apply self-improvements."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Dict, Optional

from .knowledge import KnowledgeStore, get_storage_root

LOGGER = logging.getLogger(__name__)

SELF_UPDATE_DOMAIN = "self.update"

if TYPE_CHECKING:  # pragma: no cover - circular import guard
    from assistant.core.assistant import JarvisAssistant


def _slugify(name: str) -> str:
    slug = name.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug or "update"


@dataclass
class SelfUpdateWorkspace:
    """Stores snippets that Harman can execute to enhance itself."""

    store: KnowledgeStore
    base_dir: Optional[Path] = None

    def __post_init__(self) -> None:
        base = Path(self.base_dir) if self.base_dir else get_storage_root() / "self-updates"
        base.mkdir(parents=True, exist_ok=True)
        self._base = base

    # ------------------------------------------------------------------
    def record_update(self, name: str, code: str, assistant: Optional["JarvisAssistant"] = None) -> str:
        slug = _slugify(name)
        file_path = self._base / f"{slug}.py"
        file_path.write_text(code, encoding="utf-8")
        payload = {
            "path": str(file_path),
            "code": code,
        }
        try:
            if assistant is not None:
                self._apply_code(name, code, assistant)
        except Exception as exc:
            payload["last_error"] = str(exc)
            self.store.remember(SELF_UPDATE_DOMAIN, name, payload)
            raise
        else:
            payload["last_applied"] = time.time()
            payload.pop("last_error", None)
            self.store.remember(SELF_UPDATE_DOMAIN, name, payload)
        return f"{name} için güncelleme kaydedildi."

    def apply_all(self, assistant: "JarvisAssistant") -> None:
        entries: Dict[str, dict] = self.store.items(SELF_UPDATE_DOMAIN)
        for name, record in entries.items():
            code = record.get("code")
            if not isinstance(code, str) or not code.strip():
                continue
            try:
                self._apply_code(name, code, assistant)
                record["last_applied"] = time.time()
                self.store.remember(SELF_UPDATE_DOMAIN, name, record)
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.info("Kendini geliştirme kodu uygulanamadı (%s): %s", name, exc)
                record["last_error"] = str(exc)
                self.store.remember(SELF_UPDATE_DOMAIN, name, record)

    def _apply_code(self, name: str, code: str, assistant: "JarvisAssistant") -> None:
        namespace: Dict[str, object] = {"assistant": assistant}
        helper: Optional[Callable[..., object]] = getattr(assistant, "olustur", None)
        if helper is not None:
            namespace["olustur"] = helper
        else:
            namespace.setdefault(
                "olustur",
                lambda *args, **kwargs: LOGGER.debug(
                    "Self-update kodu 'olustur' yardımcısını çağırdı ancak tanımlı değil. args=%s kwargs=%s",
                    args,
                    kwargs,
                ),
            )
        try:
            compiled = compile(code, f"<self-update:{name}>", "exec")
        except SyntaxError as exc:
            raise RuntimeError(f"Kendini geliştirme kodu derlenemedi: {exc}") from exc
        exec(compiled, namespace, namespace)  # noqa: S102 - controlled execution environment
        apply_fn = namespace.get("apply")
        if callable(apply_fn):
            apply_fn(assistant)
        LOGGER.info("%s güncellemesi uygulandı.", name)


__all__ = ["SelfUpdateWorkspace"]
