"""Conversation history helpers for Harman."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .knowledge import KnowledgeStore


@dataclass
class ConversationEntry:
    timestamp: float
    user: str
    assistant: str
    success: bool = True
    metadata: Dict[str, str] = field(default_factory=dict)


class ConversationMemory:
    """Persist a rolling window of conversation turns in the knowledge store."""

    def __init__(
        self,
        store: KnowledgeStore,
        domain: str = "conversation.history",
        key: str = "entries",
        max_entries: int = 200,
    ) -> None:
        self.store = store
        self.domain = domain
        self.key = key
        self.max_entries = max_entries
        self._entries: List[ConversationEntry] = []
        self._load()

    # ------------------------------------------------------------------
    def _load(self) -> None:
        record = self.store.recall(self.domain, self.key)
        entries: List[ConversationEntry] = []
        if record:
            raw_entries = record.get("entries")
            if isinstance(raw_entries, list):
                for raw in raw_entries:
                    if not isinstance(raw, dict):
                        continue
                    entry = ConversationEntry(
                        timestamp=float(raw.get("timestamp", time.time())),
                        user=str(raw.get("user", "")),
                        assistant=str(raw.get("assistant", "")),
                        success=bool(raw.get("success", True)),
                        metadata={str(k): str(v) for k, v in (raw.get("metadata") or {}).items()},
                    )
                    entries.append(entry)
        self._entries = entries[-self.max_entries :]

    def _save(self) -> None:
        payload = {
            "entries": [
                {
                    "timestamp": entry.timestamp,
                    "user": entry.user,
                    "assistant": entry.assistant,
                    "success": entry.success,
                    "metadata": dict(entry.metadata),
                }
                for entry in self._entries[-self.max_entries :]
            ]
        }
        self.store.remember(self.domain, self.key, payload)

    # ------------------------------------------------------------------
    def remember(
        self,
        user_text: str,
        assistant_text: str,
        *,
        success: bool = True,
        metadata: Optional[Dict[str, str]] = None,
    ) -> None:
        entry = ConversationEntry(
            timestamp=time.time(),
            user=user_text,
            assistant=assistant_text,
            success=success,
            metadata=dict(metadata or {}),
        )
        self._entries.append(entry)
        self._entries = self._entries[-self.max_entries :]
        self._save()

    def recent(self, limit: int = 5) -> List[ConversationEntry]:
        return list(self._entries[-limit:])

    def summary(self, limit: int = 5) -> str:
        entries = self.recent(limit)
        if not entries:
            return "Henüz kayıtlı bir konuşmamız yok."
        lines: List[str] = []
        for entry in entries:
            state = "başarılı" if entry.success else "başarısız"
            lines.append(f"Sen: {entry.user}")
            lines.append(f"Harman ({state}): {entry.assistant}")
        return "\n".join(lines)

    def search(self, phrase: str, limit: int = 5) -> List[ConversationEntry]:
        lowered = phrase.lower().strip()
        if not lowered:
            return self.recent(limit)
        results: List[ConversationEntry] = []
        for entry in reversed(self._entries):
            if lowered in entry.user.lower() or lowered in entry.assistant.lower():
                results.append(entry)
            if len(results) >= limit:
                break
        return list(results)


__all__ = ["ConversationMemory", "ConversationEntry"]

