"""Validate CUDA availability for Harman AI voice components."""

from __future__ import annotations

import importlib.util
import subprocess
import sys

TORCH_PACKAGES = [
    "torch==2.3.0+cu121",
    "torchvision==0.18.0+cu121",
    "torchaudio==2.3.0+cu121",
    "--index-url",
    "https://download.pytorch.org/whl/cu121",
]


def _ensure_torch() -> None:
    spec = importlib.util.find_spec("torch")
    if spec is None:
        print("[BILGI] torch modülü bulunamadı, yükleniyor...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", *TORCH_PACKAGES])


def main() -> int:
    try:
        _ensure_torch()
        import torch  # type: ignore
    except Exception as exc:  # pragma: no cover - runtime guard
        print(f"[UYARI] torch yüklenemedi: {exc}")
        return 1

    available = torch.cuda.is_available()
    device = "cuda" if available else "cpu"
    if available:
        print(f"✅ GPU kullanilabilir: {available} | Cihaz: {device}")
    else:
        print("⚠️ GPU bulunamadi, CPU modunda calisacak.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
