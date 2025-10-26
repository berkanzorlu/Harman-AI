<#
Author: Harman AI Codex Team
Purpose: End-to-end Windows build & launch orchestrator for Harman AI Supreme.
TODOs:
    - Replace placeholder project paths when actual Visual Studio solutions are added.
    - Extend error handling once CI integration is available.
#>
[CmdletBinding()]
param(
    [string]$PythonExecutable = "python",
    [string]$EntryScript = "core/orchestrator.py",
    [string]$SolutionPath = "ui/HarmanAISupreme.sln",
    [string]$CppProjectPath = "system_agent/AgentService.vcxproj",
    [string]$ProtoFile = "schemas/agent_service.proto",
    [string]$InstallerScript = "updater/installer.iss",
    [switch]$SkipTests,
    [switch]$LaunchAfterBuild
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Section {
    param([string]$Message)
    Write-Host "`n==== $Message ====\n" -ForegroundColor Cyan
}

function Resolve-VenvPython {
    param([string]$BasePython)
    $venvPath = Join-Path -Path (Get-Location) -ChildPath ".venv"
    $scriptsPath = Join-Path -Path $venvPath -ChildPath "Scripts"
    $venvPython = Join-Path -Path $scriptsPath -ChildPath "python.exe"

    if (-not (Test-Path $venvPath)) {
        Write-Host "Sanal ortam oluşturuluyor: $venvPath"
        & $BasePython -m venv $venvPath
    }

    if (-not (Test-Path $venvPython)) {
        throw "Sanal ortam Python yürütücüsü bulunamadı: $venvPython"
    }

    return $venvPython
}

function Install-PythonDependencies {
    param([string]$PythonPath)
    Write-Host "pip güncelleniyor ve bağımlılıklar yükleniyor"
    & $PythonPath -m pip install --upgrade pip
    if (Test-Path "requirements.txt") {
        & $PythonPath -m pip install -r requirements.txt
    }
    else {
        Write-Warning "requirements.txt bulunamadı, bağımlılık yükleme adımı atlandı."
    }
}

function Run-PythonTests {
    param([string]$PythonPath)
    if ($SkipTests) {
        Write-Warning "Smoke testleri isteğiniz üzerine atlandı."
        return
    }

    if (Get-Command pytest -ErrorAction SilentlyContinue) {
        Write-Host "pytest ile smoke testleri çalıştırılıyor"
        & $PythonPath -m pytest
    }
    else {
        Write-Host "pytest modülü mevcut değil, sanal ortam üzerinden kuruluyor"
        & $PythonPath -m pip install pytest
        & $PythonPath -m pytest
    }
}

function Ensure-Tool {
    param(
        [string]$ToolName,
        [string]$FallbackMessage
    )

    $command = Get-Command $ToolName -ErrorAction SilentlyContinue
    if ($null -eq $command) {
        Write-Warning $FallbackMessage
        return $null
    }

    return $command.Path
}

function Build-PythonExecutable {
    param([string]$PythonPath, [string]$TargetScript)

    if (-not (Test-Path $TargetScript)) {
        Write-Warning "PyInstaller için hedef script bulunamadı: $TargetScript. Adım atlanıyor."
        return $null
    }

    Write-Host "PyInstaller ile $TargetScript paketleniyor"
    & $PythonPath -m pip install PyInstaller | Out-Null
    $buildArgs = @("-m", "PyInstaller", "--name", "harman_core", "--onefile", $TargetScript)
    & $PythonPath $buildArgs

    $distPath = Join-Path -Path (Join-Path -Path (Get-Location) -ChildPath "dist") -ChildPath "harman_core.exe"
    if (Test-Path $distPath) {
        Write-Host "PyInstaller çıktısı: $distPath"
        return $distPath
    }

    Write-Warning "PyInstaller çıktısı bulunamadı. Lütfen logları inceleyin."
    return $null
}

function Generate-ProtoBindings {
    param([string]$ProtoPath)

    if (-not (Test-Path $ProtoPath)) {
        Write-Warning "Proto dosyası bulunamadı: $ProtoPath. gRPC bağları oluşturulmadı."
        return
    }

    $protoc = Ensure-Tool -ToolName "protoc" -FallbackMessage "protoc yürütücüsü bulunamadı. Lütfen Protobuf araçlarını PATH'e ekleyin."
    if ($null -eq $protoc) {
        return
    }

    $protoDir = Split-Path -Path $ProtoPath -Parent
    $cppOut = "system_agent/generated"
    $csOut = "ui/generated"
    New-Item -ItemType Directory -Force -Path $cppOut | Out-Null
    New-Item -ItemType Directory -Force -Path $csOut | Out-Null

    Write-Host "protoc ile C++ ve C# bağları oluşturuluyor"
    & $protoc "--proto_path=$protoDir" "--cpp_out=$cppOut" "--csharp_out=$csOut" (Resolve-Path $ProtoPath)
}

function Build-DotNetSolution {
    param([string]$Solution)

    if (-not (Test-Path $Solution)) {
        Write-Warning "WPF çözümü bulunamadı: $Solution. Adım atlanıyor."
        return
    }

    $msbuild = Ensure-Tool -ToolName "msbuild" -FallbackMessage "msbuild bulunamadı. Lütfen Visual Studio Geliştirici Komut İstemini kullanın."
    if ($null -eq $msbuild) {
        return
    }

    Write-Host "MSBuild ile .NET çözümü derleniyor"
    & $msbuild $Solution /t:Build /p:Configuration=Release
}

function Build-CppService {
    param([string]$Project)

    if (-not (Test-Path $Project)) {
        Write-Warning "C++ projesi bulunamadı: $Project. Adım atlanıyor."
        return
    }

    $msbuild = Ensure-Tool -ToolName "msbuild" -FallbackMessage "msbuild bulunamadı. Lütfen Visual Studio Geliştirici Komut İstemini kullanın."
    if ($null -eq $msbuild) {
        return
    }

    Write-Host "MSBuild ile C++ servisi derleniyor"
    & $msbuild $Project /t:Build /p:Configuration=Release
}

function Build-Installer {
    param([string]$ScriptPath)

    if (-not (Test-Path $ScriptPath)) {
        Write-Warning "Inno Setup betiği bulunamadı: $ScriptPath. Adım atlanıyor."
        return $null
    }

    $iscc = Ensure-Tool -ToolName "iscc" -FallbackMessage "ISCC (Inno Setup) yürütücüsü bulunamadı. Lütfen Inno Setup'u kurun ve PATH'e ekleyin."
    if ($null -eq $iscc) {
        return $null
    }

    Write-Host "Inno Setup ile yükleyici paketleniyor"
    & $iscc $ScriptPath
    $outputDir = Split-Path -Path $ScriptPath -Parent
    $installer = Join-Path -Path $outputDir -ChildPath "Output\HarmanAI_Setup.exe"
    if (Test-Path $installer) {
        Write-Host "Yükleyici üretildi: $installer"
        return $installer
    }

    Write-Warning "Yükleyici çıktısı bulunamadı. Inno Setup loglarını kontrol edin."
    return $null
}

Write-Section "Python Ortamı"
$venvPython = Resolve-VenvPython -BasePython $PythonExecutable
Install-PythonDependencies -PythonPath $venvPython
Run-PythonTests -PythonPath $venvPython

Write-Section "PyInstaller Paketlemesi"
$pythonExePath = Build-PythonExecutable -PythonPath $venvPython -TargetScript $EntryScript

Write-Section "gRPC Bağı Oluşturma"
Generate-ProtoBindings -ProtoPath $ProtoFile

Write-Section ".NET WPF Derlemesi"
Build-DotNetSolution -Solution $SolutionPath

Write-Section "C++ Servis Derlemesi"
Build-CppService -Project $CppProjectPath

Write-Section "Inno Setup Paketlemesi"
$installerPath = Build-Installer -ScriptPath $InstallerScript

if ($LaunchAfterBuild) {
    Write-Section "Uygulama Başlatma"
    $launchTarget = if (Test-Path $pythonExePath) { $pythonExePath } elseif (Test-Path $installerPath) { $installerPath } else { $null }
    if ($null -eq $launchTarget) {
        Write-Warning "Başlatılacak yürütülebilir bulunamadı. Lütfen önceki adımları gözden geçirin."
    }
    else {
        Write-Host "Başlatılıyor: $launchTarget"
        Start-Process $launchTarget
    }
}

Write-Section "İşlem Tamamlandı"
Write-Host "Tüm adımlar tamamlandı. Yukarıdaki uyarıları gözden geçirin."
