"""
Author: Harman AI Codex Team
Purpose: Record experiences for self-learning.
TODOs:
    - Store detailed context including screen captures and errors.
    - Add analytics dashboards for experience review.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List


@dataclass
class ExperienceRecord:
    """Single logged experience entry."""

    timestamp: datetime
    status: str
    description: str


class ExperienceLog:
    """In-memory log of experiences."""

    def __init__(self) -> None:
        self._records: List[ExperienceRecord] = []

    def add_record(self, status: str, description: str) -> ExperienceRecord:
        """Add a new experience record."""

        record = ExperienceRecord(timestamp=datetime.utcnow(), status=status, description=description)
        self._records.append(record)
        return record

    def list_records(self) -> List[ExperienceRecord]:
        """Return all logged experiences."""

        return list(self._records)


__all__ = ["ExperienceLog", "ExperienceRecord"]
