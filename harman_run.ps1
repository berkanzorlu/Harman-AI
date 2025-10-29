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

# Sanal ortam değişkenlerini iç komutlar için hazırla
cmd /c "call `"$activateBat`" >nul 2>&1"

$envScriptPath = Join-Path $scriptDir "scripts\windows\export_env.py"
try {
    $envOutput = & $pythonExe $envScriptPath $scriptDir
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

if (-not $Env:HARMAN_LICENSE_URL -or [string]::IsNullOrWhiteSpace($Env:HARMAN_LICENSE_URL)) {
    $env:HARMAN_LICENSE_URL = "http://127.0.0.1:8000/"
}

$gpuScriptPath = Join-Path $scriptDir "scripts\windows\gpu_check.py"
try {
    & $pythonExe $gpuScriptPath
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
