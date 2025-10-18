"""Core assistant interfaces."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, MutableMapping

from assistant.automation.apps import ApplicationLaunchError, launch_application


@dataclass(slots=True)
class JarvisResponse:
    """Represents a response returned by :class:`JarvisAssistant`."""

    success: bool
    message: str
    details: MutableMapping[str, Any] = field(default_factory=dict)


class JarvisAssistant:
    """High level orchestration for handling automation requests."""

    def open_app_handler(
        self,
        command: str | list[str],
        *,
        cwd: str | None = None,
    ) -> JarvisResponse:
        """Attempt to launch ``command`` and return a :class:`JarvisResponse`.

        Any failure reported by :func:`launch_application` is converted into a
        structured response that surfaces the underlying error message for the
        caller so that it can be relayed to the user.
        """

        try:
            process = launch_application(command, cwd=cwd)
        except ApplicationLaunchError as exc:
            message = "Uygulama başlatılamadı."
            details: MutableMapping[str, Any] = {
                "command": exc.command,
                "error": exc.reason,
            }
            if exc.original_exception is not None:
                details["exception_type"] = type(exc.original_exception).__name__
            return JarvisResponse(success=False, message=message, details=details)

        return JarvisResponse(
            success=True,
            message="Uygulama başarıyla başlatıldı.",
            details={
                "pid": process.pid,
                "command": command,
                "cwd": cwd,
            },
        )
