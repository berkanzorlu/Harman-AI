"""
Author: Harman AI Codex Team
Purpose: Define base interface for application adapters.
TODOs:
    - Implement discovery of adapter manifests.
    - Provide real automation hooks per application.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict


class AppAdapterBase(ABC):
    """Base class for application automation adapters."""

    name: str

    @abstractmethod
    def open_document(self, path: str) -> bool:
        """Open a document in the target application."""

    @abstractmethod
    def perform_action(self, action: str, parameters: Dict[str, str]) -> bool:
        """Perform a named action within the application."""


class ExcelAdapter(AppAdapterBase):
    """Example adapter for Microsoft Excel automation."""

    name = "Excel"

    def open_document(self, path: str) -> bool:
        return True

    def perform_action(self, action: str, parameters: Dict[str, str]) -> bool:
        return True


__all__ = ["AppAdapterBase", "ExcelAdapter"]
