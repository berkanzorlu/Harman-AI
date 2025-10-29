"""PyInstaller entrypoint for Harman voice assistant executable."""
from __future__ import annotations

from assistant.voice import main


if __name__ == "__main__":
    raise SystemExit(main())
