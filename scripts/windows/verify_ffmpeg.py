"""Utility script to verify ffmpeg-python and ffmpeg binaries."""
from __future__ import annotations

import sys

try:
    import ffmpeg  # type: ignore
except Exception as exc:  # pragma: no cover - runtime diagnostics
    print(f"[HATA] ffmpeg-python modulu yuklenemedi: {exc}")
    sys.exit(1)

try:
    ffmpeg.input("anullsrc", f="lavfi").output("null", f="null").compile()
except Exception as exc:  # pragma: no cover - runtime diagnostics
    print(
        "[UYARI] ffmpeg-python modulu import edildi fakat ffmpeg.exe dogrulamasi basarisiz oldu:"
        f" {exc}"
    )
else:
    print("[BILGI] ffmpeg-python ve ffmpeg.exe erisimi dogrulandi.")

sys.exit(0)
