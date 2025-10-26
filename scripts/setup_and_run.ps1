<#
Author: Harman AI Scaffold Generator
Purpose: Provide a one-step helper for Windows to create a Python virtual environment,
         install dependencies, and execute smoke tests for the Harman AI Supreme scaffold.
TODO: Extend to cover building the WPF UI and C++ agent when their build pipelines are wired in.
#>

[CmdletBinding()]
param(
    [string]$PythonExecutable = "python"
)

$ErrorActionPreference = "Stop"

function Test-CommandExists {
    param(
        [Parameter(Mandatory = $true)][string]$Name
    )
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Gerekli komut bulunamadı: $Name"
    }
}

function Assert-PythonVersion {
    param(
        [Parameter(Mandatory = $true)][string]$Executable
    )
    $version = & $Executable -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    $parts = $version.Split('.')
    if ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 10)) {
        throw "Python 3.10 veya üzeri gerekli. Tespit edilen sürüm: $version"
    }
}

function Initialize-Venv {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string]$Path
    )
    if (-not (Test-Path $Path)) {
        Write-Host "[INFO] Sanal ortam oluşturuluyor: $Path"
        & $Executable -m venv $Path
    } else {
        Write-Host "[INFO] Var olan sanal ortam kullanılacak: $Path"
    }
}

function Install-Requirements {
    param(
        [Parameter(Mandatory = $true)][string]$VenvPath,
        [Parameter(Mandatory = $true)][string]$RepoRoot
    )
    $activate = Join-Path $VenvPath "Scripts\Activate.ps1"
    . $activate
    $requirements = Join-Path $RepoRoot "requirements.txt"
    if (Test-Path $requirements) {
        Write-Host "[INFO] Bağımlılıklar yükleniyor"
        pip install --upgrade pip
        pip install -r $requirements
    } else {
        Write-Host "[WARN] requirements.txt bulunamadı, yükleme atlandı"
    }
}

function Invoke-SmokeTests {
    Write-Host "[INFO] Smoke testleri çalıştırılıyor"
    python -m pytest
}

$repoRoot = (Resolve-Path "$PSScriptRoot\..\").Path
$venvPath = Join-Path $repoRoot ".venv"

Test-CommandExists -Name $PythonExecutable
Assert-PythonVersion -Executable $PythonExecutable
Initialize-Venv -Executable $PythonExecutable -Path $venvPath
Install-Requirements -VenvPath $venvPath -RepoRoot $repoRoot
Invoke-SmokeTests

Write-Host "[INFO] Harman AI Supreme Windows kurulumu tamamlandı."
