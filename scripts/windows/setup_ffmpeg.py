"""Automated FFmpeg developer package bootstrap for Harman AI on Windows.

This script downloads and extracts an FFmpeg build that contains the
necessary developer libraries required for compiling PyAV. It is a
no-op on non-Windows platforms or when the target library already exists.
"""
from __future__ import annotations

import os
import platform
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

DEFAULT_URL = (
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
    "ffmpeg-master-latest-win64-gpl-shared.zip"
)
TARGET_DIR = Path(os.environ.get("HARMAN_FFMPEG_ROOT", r"C:\\ffmpeg"))
REQUIRED_LIB = TARGET_DIR / "lib" / "avformat.lib"


def _log(message: str) -> None:
    print(f"[FFMPEG] {message}")


def ensure_ffmpeg() -> int:
    if platform.system().lower() != "windows":
        return 0

    if REQUIRED_LIB.exists():
        _log(f"Developer libraries already present at {REQUIRED_LIB}")
        return 0

    url = os.environ.get("HARMAN_FFMPEG_URL", DEFAULT_URL)
    _log(f"Developer libraries not found. Downloading build from {url} ...")

    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            archive_path = Path(tmp_dir) / "ffmpeg.zip"
            with urlopen(url) as response, open(archive_path, "wb") as archive_file:
                shutil.copyfileobj(response, archive_file)

            with zipfile.ZipFile(archive_path) as archive:
                archive.extractall(tmp_dir)

            extracted_root = None
            for candidate in Path(tmp_dir).iterdir():
                if candidate.is_dir() and (candidate / "lib").exists():
                    extracted_root = candidate
                    break

            if extracted_root is None:
                raise RuntimeError("FFmpeg archive did not contain expected layout")

            TARGET_DIR.mkdir(parents=True, exist_ok=True)
            for subdir in ("bin", "include", "lib", "presets", "share"):
                src = extracted_root / subdir
                if not src.exists():
                    continue
                dest = TARGET_DIR / subdir
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(src, dest)
    except Exception as exc:  # pragma: no cover - defensive logging for setup script
        _log(f"Failed to download or extract FFmpeg developer build: {exc}")
        return 1

    if REQUIRED_LIB.exists():
        _log(f"FFmpeg developer libraries installed under {TARGET_DIR}")
        return 0

    _log("Installation completed but avformat.lib was not found")
    return 1


if __name__ == "__main__":
    sys.exit(ensure_ffmpeg())
