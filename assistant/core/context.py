"""Runtime context and capability management for the assistant."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional


def _default_capabilities() -> Dict[str, bool]:
    return {
        "speech.recognition": False,
        "speech.synthesis": False,
        "system.windows": False,
        "system.files": True,
        "system.apps": False,
        "system.clipboard": False,
        "system.input": False,
        "system.ocr": False,
        "internet.spotify": False,
        "internet.browser": False,
        "productivity.excel": False,
    }


@dataclass
class AssistantContext:
    """Carries feature flags and environment information."""

    user_name: str = "User"
    language: str = "tr-TR"
    capabilities: Dict[str, bool] = field(default_factory=_default_capabilities)

    def enable(self, capability: str) -> None:
        self.capabilities[capability] = True

    def disable(self, capability: str) -> None:
        self.capabilities[capability] = False

    def is_enabled(self, capability: str) -> bool:
        return self.capabilities.get(capability, False)

    def summary(self) -> str:
        enabled = ", ".join(sorted(key for key, value in self.capabilities.items() if value)) or "none"
        return f"AssistantContext(user={self.user_name}, language={self.language}, enabled=[{enabled}])"

