@echo off
setlocal ENABLEDELAYEDEXPANSION

REM ===== Harman AI PyInstaller paketleme betigi =====
REM Bu betik, sesli mod veya masaustu UI icin tek dosya exe olusturur.

if not exist ..\.venv\Scripts\python.exe (
    echo [HATA] Sanal ortam bulunamadi. Lutfen once windows_setup.bat calistirin.
    exit /b 1
)

call ..\.venv\Scripts\activate
if errorlevel 1 (
    echo [HATA] Sanal ortam etkinlestirilemedi.
    exit /b 1
)

python -m pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo [BILGI] PyInstaller yukleniyor...
    pip install pyinstaller
)

echo Harman AI icin olusturmak istediginiz exe'yi secin:
echo    [1] Sesli Asistan (HarmanVoice.exe)
echo    [2] Masaustu Arayuzu (HarmanDesktop.exe)
echo    [3] Her ikisi
choice /C 123 /N /M "Seciminiz: "

set "PYI_ARGS=--noconfirm --clean --collect-all assistant --collect-all audio"
set "SCRIPT_DIR=%~dp0"
set "VOICE_CMD=pyinstaller %PYI_ARGS% --onefile "%SCRIPT_DIR%entry_voice.py" --name HarmanVoice"
set "UI_CMD=pyinstaller %PYI_ARGS% --onefile "%SCRIPT_DIR%entry_ui.py" --name HarmanDesktop"

if errorlevel 3 goto BUILD_BOTH
if errorlevel 2 goto BUILD_UI
if errorlevel 1 goto BUILD_VOICE

goto END

:BUILD_VOICE
echo [BILGI] HarmanVoice.exe olusturuluyor...
%VOICE_CMD%
goto END

:BUILD_UI
echo [BILGI] HarmanDesktop.exe olusturuluyor...
%UI_CMD%
goto END

:BUILD_BOTH
echo [BILGI] HarmanVoice.exe ve HarmanDesktop.exe olusturuluyor...
%VOICE_CMD%
if errorlevel 1 goto END
%UI_CMD%

goto END

:END
echo.
echo [BILGI] Islemler tamamlandi. Olusan exe dosyalari dist\ klasorundedir.
endlocal
