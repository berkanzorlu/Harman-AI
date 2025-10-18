"""Application management helpers for Windows automation."""

from __future__ import annotations

import os
import platform
import shlex
import subprocess
from pathlib import Path
from typing import Iterable, Optional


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

    # Fall back to shell execution. We wrap the command in quotes to handle spaces.
    quoted_target = shlex.quote(target)
    cmd = " ".join([quoted_target, *map(shlex.quote, arguments)]) if arguments else quoted_target
    subprocess.Popen(cmd, shell=True)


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


__all__ = ["launch_application", "terminate_process"]

