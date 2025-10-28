param()
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $scriptDir

$venvPath = Join-Path $scriptDir ".venv"
$activateBat = Join-Path $venvPath "Scripts\activate.bat"
$pythonExe = Join-Path $venvPath "Scripts\python.exe"

if (-not (Test-Path $activateBat)) {
    Write-Host "[HATA] Sanal ortam bulunamadı. Lütfen önce harman_install.bat komutunu çalıştırın." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $pythonExe)) {
    Write-Host "[HATA] Sanal ortam içindeki python.exe bulunamadı: $pythonExe" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path "C:\harman")) {
    New-Item -ItemType Directory -Path "C:\harman" | Out-Null
}
$env:HARMAN_HOME = "C:\harman"

# Aktif ortamı iç komutlarda kullanmak için
cmd /c "call `"$activateBat`" >nul 2>&1"

$envScript = @"
import json
import os
from pathlib import Path

paths = [Path(r"$scriptDir\assistant\config\settings.json")]
harman_home = os.getenv("HARMAN_HOME") or r"C:\\harman"
paths.append(Path(harman_home).expanduser() / "config.json")

discovered = {}
for candidate in paths:
    if not candidate.exists():
        continue
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except Exception:
        continue
    if isinstance(data, dict):
        api_section = data.get("api_keys") if isinstance(data.get("api_keys"), dict) else {}
        settings_section = data.get("settings") if isinstance(data.get("settings"), dict) else {}
        for key, env_name in (("openrouter", "OPENROUTER_API_KEY"), ("gemini", "GEMINI_API_KEY")):
            value = ""
            if api_section:
                value = api_section.get(key, value) or value
            if settings_section:
                value = settings_section.get(f"{key}_api_key", value) or value
            if isinstance(value, str) and value.strip():
                discovered.setdefault(env_name, value.strip())
for env_name, value in discovered.items():
    print(f"{env_name}={value}")
"@

try {
    $envOutput = & $pythonExe -c $envScript
    foreach ($line in $envOutput) {
        if ([string]::IsNullOrWhiteSpace($line)) { continue }
        $parts = $line.Split("=",2)
        if ($parts.Count -eq 2) {
            Set-Item -Path Env:$($parts[0]) -Value $parts[1]
        }
    }
} catch {
    Write-Host "[UYARI] API anahtarları otomatik yüklenemedi: $_" -ForegroundColor Yellow
}

$gpuScript = @"
import importlib.util
import subprocess
import sys

TORCH_WHEEL = ["torch==2.3.0+cu121", "torchvision==0.18.0+cu121", "torchaudio==2.3.0+cu121", "--index-url", "https://download.pytorch.org/whl/cu121"]

def ensure_torch():
    spec = importlib.util.find_spec("torch")
    if spec is None:
        print("[BILGI] torch modülü bulunamadı, yükleniyor...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", *TORCH_WHEEL])

def main():
    try:
        ensure_torch()
        import torch  # type: ignore
    except Exception as exc:  # pragma: no cover
        print(f"[UYARI] torch yüklenemedi: {exc}")
        return
    available = torch.cuda.is_available()
    device = "cuda" if available else "cpu"
    if available:
        print(f"✅ GPU kullanılabilir: {available} | Cihaz: {device}")
    else:
        print("⚠️ GPU bulunamadı, CPU modunda çalışacak.")

if __name__ == "__main__":
    main()
"@

try {
    & $pythonExe -c $gpuScript
} catch {
    Write-Host "[UYARI] GPU durumu doğrulanamadı: $_" -ForegroundColor Yellow
}

function Start-Api {
    Start-Process -FilePath "cmd.exe" -ArgumentList "/k", "call `"$activateBat`" && cd /d `"$scriptDir\server`" && `"$pythonExe`" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
    Start-Sleep -Seconds 3
}

function Start-Voice {
    & $pythonExe -m assistant.voice
}

function Start-Ui {
    & $pythonExe -m assistant.ui.desktop_app
}

function Setup-Api {
    & $pythonExe "$scriptDir\server\server_setup.py"
}

while ($true) {
    Write-Host ""
    Write-Host "Hangi bileşenler başlatılsın?"
    Write-Host "  [1] Sadece sesli asistan"
    Write-Host "  [2] Sesli asistan + Harman Cloud API"
    Write-Host "  [3] Sesli asistan + Masaüstü Paneli + Harman Cloud API"
    Write-Host "  [4] Yalnızca masaüstü paneli"
    Write-Host "  [5] Harman Cloud API kurulumu"
    Write-Host "  [6] Çıkış"
    $choice = Read-Host "Seçiminiz (1-6)"
    switch ($choice) {
        "1" { Start-Voice }
        "2" { Start-Api; Start-Voice }
        "3" { Start-Api; Start-Process -FilePath "cmd.exe" -ArgumentList "/k", "call `"$activateBat`" && cd /d `"$scriptDir`" && `"$pythonExe`" -m assistant.ui.desktop_app"; Start-Voice }
        "4" { Start-Ui }
        "5" { Setup-Api }
        "6" { break }
        Default { Write-Host "Geçersiz seçim." -ForegroundColor Yellow }
    }
}

Write-Host "[BILGI] Çalıştırma betiği sonlandı."
