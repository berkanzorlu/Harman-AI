@echo off
setlocal ENABLEDELAYEDEXPANSION

REM ===== Harman AI Windows Kurulum ve Calistirma =====
REM Bu betik Python sanal ortami olusturur, bagimliliklari kurar ve asistani calistirir.
REM Yonetici yetkileri gerektirmez; PowerShell veya Komut Istemi'nden calistirabilirsiniz.

set "VENV_DIR=.venv"
set "PYTHON_CMD=python"

where %PYTHON_CMD% >nul 2>&1
if errorlevel 1 (
    echo [HATA] Python sistem PATH'inde bulunamadi. Lutfen Python 3.9+ kurup tekrar deneyin.
    exit /b 1
)

if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo [BILGI] Sanal ortam olusturuluyor: %VENV_DIR%
    %PYTHON_CMD% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [HATA] Sanal ortam olusturulamadi.
        exit /b 1
    )
) else (
    echo [BILGI] Var olan sanal ortam kullaniliyor.
)

call "%VENV_DIR%\Scripts\activate"
if errorlevel 1 (
    echo [HATA] Sanal ortam etkinlestirilemedi.
    exit /b 1
)

echo [BILGI] pip guncelleniyor...
python -m pip install --upgrade pip >nul

echo [BILGI] Bagimliliklar yukleniyor...
pip install -r requirements.txt
if errorlevel 1 (
    echo [HATA] Bagimliliklar yuklenirken hata olustu.
    exit /b 1
)

if not exist "C:\harman" (
    echo [BILGI] C:\harman dizini olusturuluyor...
    mkdir "C:\harman" >nul 2>&1
)

if not defined HARMAN_HOME (
    set "HARMAN_HOME=C:\harman"
)

REM Varsayilan TTS ve API ayarlari - ortam degiskeninizde yoksa atanin
if not defined TTS_ENDPOINT_URL (
    set "TTS_ENDPOINT_URL=http://127.0.0.1:7860/"
)
if not defined TTS_SPEED (
    set "TTS_SPEED=1.0"
)
if not defined TTS_PITCH (
    set "TTS_PITCH=1.0"
)
if not defined GEMINI_API_KEY (
    set "GEMINI_API_KEY=AIzaSyBQAEcBR-R0XEAbwmRh-ZyIoqrysojdkgE"
)
echo.
echo Harman AI hazir! Lutfen calistirmak istediginiz modu secin:
echo    [1] Komut satiri (CLI)
echo    [2] Sesli asistan (VOICE)
echo    [3] Masaustu arayuzu (UI)
echo.
choice /C 123 /N /M "Seciminiz: "
if errorlevel 3 goto RUN_UI
if errorlevel 2 goto RUN_VOICE
if errorlevel 1 goto RUN_CLI

goto END

:RUN_CLI
echo.
echo [BILGI] CLI modu baslatiliyor...
python -m assistant.cli --interactive
goto END

:RUN_VOICE
echo.
echo [BILGI] Sesli asistan modu baslatiliyor...
python -m assistant.voice

goto END

:RUN_UI
echo.
echo [BILGI] Masaustu arayuzu baslatiliyor...
python -m assistant.ui.desktop_app

goto END

:END
echo.
echo [BILGI] Betik sonlandi.
endlocal
