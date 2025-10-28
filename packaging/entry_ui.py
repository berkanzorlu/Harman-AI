"""PyInstaller entrypoint for Harman desktop UI executable."""
from __future__ import annotations

from assistant.ui.desktop_app import launch_desktop_ui


if __name__ == "__main__":
    launch_desktop_ui()
