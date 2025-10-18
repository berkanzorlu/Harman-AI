"""Application management helpers for Windows automation."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Iterable, List, Optional


def _ensure_windows() -> None:
    if platform.system() != "Windows":
        raise NotImplementedError("Uygulama yönetimi yalnızca Windows üzerinde desteklenir.")


def launch_application(target: str, arguments: Optional[Iterable[str]] = None) -> None:
    """Launch an executable, shortcut or document.

    Parameters
    ----------
    target:
        Path or registered application name to open.
    arguments:
        Optional argument list appended to the command.
    """

    _ensure_windows()

    arguments = list(arguments or [])
    path = Path(target)
    if path.exists():
        os.startfile(str(path))  # type: ignore[attr-defined]
        return

    resolved = shutil.which(target)
    if resolved:
        try:
            subprocess.Popen([resolved, *arguments])
            return
        except OSError as exc:  # pragma: no cover - runtime guard
            raise RuntimeError(f"{target} başlatılırken sistem hatası: {exc}") from exc

    for candidate in find_application_candidates(target, limit=1):
        try:
            os.startfile(str(candidate))  # type: ignore[attr-defined]
            return
        except OSError as exc:  # pragma: no cover - runtime guard
            raise RuntimeError(f"{candidate} açılamadı: {exc}") from exc

    ps_args: list[str] = ["powershell", "-NoLogo", "-NoProfile", "-Command"]
    escaped_target = target.replace("'", "''")
    if arguments:
        escaped_args = ",".join(f"'" + arg.replace("'", "''") + "'" for arg in arguments)
        script = f"Start-Process -FilePath '{escaped_target}' -ArgumentList {escaped_args}"
    else:
        script = f"Start-Process -FilePath '{escaped_target}'"
    result = subprocess.run(
        [*ps_args, script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    if result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip() or f"{target} çalıştırılamadı"
        raise RuntimeError(message)


def find_application_candidates(query: str, limit: int = 20) -> List[Path]:
    """Search common Windows locations for shortcuts or executables matching ``query``."""

    _ensure_windows()

    query_lower = query.strip().lower()
    if not query_lower:
        return []

    results: List[Path] = []

    def _collect(base: Optional[str], relative: str, pattern: str) -> None:
        if not base:
            return
        root = Path(base) / relative
        if not root.exists():
            return
        try:
            for candidate in root.rglob(pattern):
                if query_lower in candidate.stem.lower():
                    results.append(candidate)
                    if len(results) >= limit:
                        return
        except OSError:
            return

    start_menu_paths = [
        (os.getenv("PROGRAMDATA"), "Microsoft/Windows/Start Menu/Programs", "*.lnk"),
        (os.getenv("APPDATA"), "Microsoft/Windows/Start Menu/Programs", "*.lnk"),
    ]
    for base, relative, pattern in start_menu_paths:
        _collect(base, relative, pattern)
        if len(results) >= limit:
            return results

    program_dirs = [
        os.getenv("PROGRAMFILES"),
        os.getenv("PROGRAMFILES(X86)"),
        os.getenv("LOCALAPPDATA"),
    ]
    for base in program_dirs:
        _collect(base, "", "*.exe")
        if len(results) >= limit:
            break

    unique: List[Path] = []
    seen = set()
    for candidate in results:
        try:
            key = candidate.resolve().as_posix().lower()
        except OSError:
            key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique


def terminate_process(identifier: str) -> bool:
    """Terminate a process by name or PID.

    Returns ``True`` when Windows reports success.
    """

    _ensure_windows()

    try:
        int(identifier)
        args = ["taskkill", "/PID", identifier, "/F"]
    except ValueError:
        args = ["taskkill", "/IM", identifier, "/F"]

    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    return result.returncode == 0


__all__ = ["launch_application", "terminate_process", "find_application_candidates"]

