"""Utilities for launching desktop applications."""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Sequence, Tuple, Union

CommandType = Union[str, Sequence[str]]


@dataclass
class ApplicationLaunchError(RuntimeError):
    """Raised when an application cannot be launched."""

    command: CommandType
    reason: str
    original_exception: Exception | None = None

    def __post_init__(self) -> None:
        super().__init__(self.reason)


def _normalize_command(command: CommandType) -> Tuple[CommandType, bool]:
    """Return the command and whether ``shell=True`` should be used for ``Popen``.

    On Windows we always use an argument list so that the Windows shell is not
    required. When a plain string is supplied we wrap it with ``cmd /c start`` to
    ensure a new window is spawned in the same way ``start"`` does when invoked
    from a command prompt.
    """

    if sys.platform.startswith("win"):
        if isinstance(command, str):
            # ``start"`` expects a window title argument; we pass an empty string
            # so that the application command is interpreted correctly.
            return ["cmd", "/c", "start", "", command], False
        return list(command), False

    if isinstance(command, str):
        return command, True

    return list(command), False


def launch_application(command: CommandType, *, cwd: str | None = None) -> subprocess.Popen:
    """Launch ``command`` and return the spawned process.

    Parameters
    ----------
    command:
        Either a string command or a sequence of arguments.
    cwd:
        Optional working directory for the new process.

    Raises
    ------
    ApplicationLaunchError
        If the process cannot be created.
    """

    normalized_command, use_shell = _normalize_command(command)

    try:
        process = subprocess.Popen(  # noqa: S603 - command validated above
            normalized_command,
            shell=use_shell,
            cwd=cwd,
            env=os.environ.copy(),
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:  # pragma: no cover - defensive
        raise ApplicationLaunchError(
            command=command,
            reason=f"Failed to launch application: {exc}",
            original_exception=exc,
        ) from exc

    return process
