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

REM Varsayilan API anahtarlari - ortam degiskeninizde yoksa atanin
if not defined ELEVENLABS_API_KEY (
    set "ELEVENLABS_API_KEY=2fe2a951418acafdb30a99a3db6aa9abc56efe32cc52cead47dfc394d846f912"
)
if not defined ELEVENLABS_VOICE_ID (
    set "ELEVENLABS_VOICE_ID=21m00Tcm4TlvDq8ikWAM"
)
if not defined ELEVENLABS_VOICE (
    set "ELEVENLABS_VOICE=Belgin"
)
if not defined ELEVENLABS_LANGUAGE (
    set "ELEVENLABS_LANGUAGE=tr"
)
if not defined GEMINI_API_KEY (
    set "GEMINI_API_KEY=AIzaSyBQAEcBR-R0XEAbwmRh-ZyIoqrysojdkgE"
)
echo.
echo Harman AI hazir! Lutfen calistirmak istediginiz modu secin:
echo    [1] Komut satiri (CLI)
echo    [2] Sesli asistan (VOICE)
echo.
choice /C 12 /N /M "Seciminiz: "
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

:END
echo.
echo [BILGI] Betik sonlandi.
endlocal
