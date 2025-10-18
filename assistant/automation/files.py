"""File system helper utilities."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

try:
    from send2trash import send2trash
except ImportError:  # pragma: no cover - optional dependency
    send2trash = None  # type: ignore


def search_files(term: str, base_path: Optional[str] = None, limit: int = 100) -> List[str]:
    """Return a list of file paths that contain the search term."""

    term = term.lower()
    base = Path(base_path or Path.home())
    matches: List[str] = []
    for path in base.rglob("*"):
        if not path.is_file():
            continue
        if term and term not in path.name.lower():
            continue
        matches.append(str(path))
        if len(matches) >= limit:
            break
    return matches


def safe_delete(path: str) -> None:
    """Move a file to the recycle bin when supported, otherwise rename it."""

    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(path)

    if send2trash is not None:
        send2trash(str(file_path))
        return

    # Fallback: rename inside a dedicated .trash folder.
    trash_dir = file_path.parent / ".trash"
    trash_dir.mkdir(exist_ok=True)
    file_path.rename(trash_dir / file_path.name)


def permanent_delete(path: str) -> None:
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(path)
    file_path.unlink()


__all__ = ["search_files", "safe_delete", "permanent_delete"]

