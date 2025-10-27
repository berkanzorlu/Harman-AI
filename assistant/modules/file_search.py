"""File and directory utilities."""
from __future__ import annotations

from pathlib import Path
from typing import List


def list_directory(path: str) -> List[str]:
    directory = Path(path).expanduser()
    if not directory.exists():
        raise FileNotFoundError(f"Directory not found: {directory}")
    if not directory.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {directory}")
    return sorted(entry.name for entry in directory.iterdir())


def search(pattern: str, root: str) -> List[str]:
    root_path = Path(root).expanduser()
    if not root_path.exists():
        raise FileNotFoundError(f"Search root not found: {root_path}")
    matches: List[str] = []
    for path in root_path.rglob(pattern):
        matches.append(str(path))
    return matches


def ensure_directory(path: str) -> str:
    target = Path(path).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    return str(target)


__all__ = ["list_directory", "search", "ensure_directory"]
