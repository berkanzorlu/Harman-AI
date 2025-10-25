"""Ensure PyAV is installed via a prebuilt wheel on Windows."""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

PYAV_VERSION = os.environ.get("HARMAN_PYAV_VERSION", "10.0.0")
DEFAULT_TEMPLATE = (
    "https://github.com/PyAV-Org/PyAV/releases/download/v{version}/"
    "PyAV-{version}-{tag}-{tag}-{arch}.whl"
)


def _log(message: str) -> None:
    print(f"[PyAV] {message}")


def _has_pyav() -> bool:
    try:
        import av  # type: ignore
    except Exception:
        return False
    return True


def install_pyav() -> int:
    if platform.system().lower() != "windows":
        return 0

    if _has_pyav():
        _log("PyAV is already installed.")
        return 0

    major, minor = sys.version_info[:2]
    tag = f"cp{major}{minor}"
    arch = "win_amd64" if platform.machine().endswith("64") else "win32"
    template = os.environ.get("HARMAN_PYAV_WHEEL", DEFAULT_TEMPLATE)
    url = template.format(version=PYAV_VERSION, tag=tag, arch=arch)
    _log(f"Attempting to download wheel from {url}")

    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            wheel_path = Path(tmp_dir) / "pyav.whl"
            with urlopen(url) as response, open(wheel_path, "wb") as wheel_file:
                wheel_file.write(response.read())

            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "--no-deps", str(wheel_path)]
            )
    except Exception as exc:
        _log(f"Wheel download failed ({exc}); falling back to PyPI binary search")
        try:
            subprocess.check_call(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    f"av=={PYAV_VERSION}",
                    "--only-binary=av",
                ]
            )
        except subprocess.CalledProcessError as err:
            _log(f"PyAV installation failed: {err}")
            return err.returncode or 1
        except Exception as err:  # pragma: no cover - defensive logging
            _log(f"PyAV installation failed: {err}")
            return 1

    if not _has_pyav():
        _log("PyAV import still failing after installation attempts")
        return 1

    _log("PyAV installation successful.")
    return 0


if __name__ == "__main__":
    sys.exit(install_pyav())
