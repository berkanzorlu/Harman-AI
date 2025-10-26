"""
Author: Harman AI Codex Team
Purpose: Manage metadata and preferences via SQLite.
TODOs:
    - Implement migration system and connection pooling.
    - Expose CRUD APIs for user preferences and task logs.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict


@dataclass
class Preference:
    """Key-value preference stored in SQLite."""

    key: str
    value: str


class SQLiteStore:
    """Minimal SQLite wrapper for metadata storage."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._initialize()

    def _initialize(self) -> None:
        connection = sqlite3.connect(self._db_path)
        try:
            connection.execute("CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT)")
            connection.commit()
        finally:
            connection.close()

    def set_preference(self, pref: Preference) -> None:
        connection = sqlite3.connect(self._db_path)
        try:
            connection.execute(
                "REPLACE INTO preferences(key, value) VALUES (?, ?)",
                (pref.key, pref.value),
            )
            connection.commit()
        finally:
            connection.close()

    def get_preference(self, key: str) -> Preference | None:
        connection = sqlite3.connect(self._db_path)
        try:
            cursor = connection.execute("SELECT value FROM preferences WHERE key = ?", (key,))
            row = cursor.fetchone()
            if row:
                return Preference(key=key, value=row[0])
            return None
        finally:
            connection.close()


__all__ = ["SQLiteStore", "Preference"]
