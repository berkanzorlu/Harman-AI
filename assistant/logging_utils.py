"""Centralised logging configuration for Harman."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from assistant.learning.knowledge import get_storage_root

_CONFIGURED = False
_LOG_FILE: Optional[Path] = None
_CONSOLE_HANDLER: Optional[logging.Handler] = None
_FILE_HANDLER: Optional[logging.Handler] = None

DEFAULT_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def setup_logging(default_level: int = logging.INFO) -> Path:
    """Initialise logging handlers if they have not been configured yet."""

    global _CONFIGURED, _LOG_FILE, _CONSOLE_HANDLER, _FILE_HANDLER

    if _CONFIGURED and _LOG_FILE is not None:
        return _LOG_FILE

    log_dir = get_storage_root() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "assistant.log"

    root_logger = logging.getLogger()
    root_logger.setLevel(default_level)

    formatter = logging.Formatter(DEFAULT_FORMAT)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(default_level)
    console_handler.setFormatter(formatter)

    # Clear existing handlers so repeated initialisation is idempotent.
    root_logger.handlers = []
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    _CONFIGURED = True
    _LOG_FILE = log_path
    _CONSOLE_HANDLER = console_handler
    _FILE_HANDLER = file_handler

    return log_path


def enable_debug_logging() -> Path:
    """Increase logging verbosity for troubleshooting."""

    log_path = setup_logging(default_level=logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    if _CONSOLE_HANDLER is not None:
        _CONSOLE_HANDLER.setLevel(logging.DEBUG)
    return log_path


def disable_debug_logging() -> Path:
    """Return the logging system to the default info level."""

    log_path = setup_logging(default_level=logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    if _CONSOLE_HANDLER is not None:
        _CONSOLE_HANDLER.setLevel(logging.INFO)
    return log_path


def is_debug_logging_enabled() -> bool:
    """Check whether the root logger currently emits debug statements."""

    return logging.getLogger().getEffectiveLevel() <= logging.DEBUG


def get_log_file_path() -> Optional[Path]:
    """Return the path to the active log file if logging is configured."""

    if _LOG_FILE is not None:
        return _LOG_FILE
    # Ensure the configuration exists so callers can rely on a valid path.
    return setup_logging()


__all__ = [
    "setup_logging",
    "enable_debug_logging",
    "disable_debug_logging",
    "is_debug_logging_enabled",
    "get_log_file_path",
]

