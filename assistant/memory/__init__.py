"""Lightweight memory helpers exposed for AI integrations."""

from __future__ import annotations

import logging
from typing import List, Optional, TYPE_CHECKING

from assistant.learning.conversation import ConversationMemory
from assistant.learning.knowledge import KnowledgeStore

if TYPE_CHECKING:  # pragma: no cover - typing helpers only
    from assistant.licensing.local_manager import LicenseState

LOGGER = logging.getLogger(__name__)

_STORE = KnowledgeStore()
_CONVERSATION = ConversationMemory(_STORE)


def recall_context(user_input: str, limit: int = 5) -> str:
    """Return a short textual context block for the current user input."""

    entries = _CONVERSATION.recent(limit)
    if not entries:
        return "(Geçmiş konuşma bulunamadı.)"

    lines: List[str] = []
    for entry in entries:
        mood = "başarılı" if entry.success else "başarısız"
        lines.append(f"Berkan: {entry.user}")
        lines.append(f"Harman ({mood}): {entry.assistant}")
    lines.append(f"Yeni giriş: {user_input}")
    return "\n".join(lines)


def refresh_remote_memory() -> bool:
    """Ensure the knowledge store is synchronised with the remote service."""

    try:
        return _STORE.refresh_remote()
    except Exception as exc:  # pragma: no cover - defensive guard
        LOGGER.debug("Uzaktaki hafıza yeniden etkinleştirilemedi: %s", exc)
        return False


def update_license_credentials(state: "LicenseState", server_url: Optional[str]) -> None:
    """Forward freshly verified license credentials to the knowledge store."""

    payload = {
        "status": state.status,
        "license_key": state.license_key,
        "verified_at": state.verified_at,
        "expires_at": state.expires_at,
        "jwt": state.jwt,
        "trial_started_at": state.trial_started_at,
        "user_profile": state.user_profile,
    }
    _STORE.set_remote_credentials(payload, server_url)


__all__ = ["recall_context", "refresh_remote_memory", "update_license_credentials"]

