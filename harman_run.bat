@echo off
setlocal ENABLEEXTENSIONS

set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

set "VENV_DIR=%SCRIPT_DIR%.venv"
set "ACTIVATE_CMD=%VENV_DIR%\Scripts\activate.bat"
set "PYTHON_CMD=%VENV_DIR%\Scripts\python.exe"


title Harman AI Calistirma Paneli
echo =============================================================
echo   Harman AI Baslatma Yardimcisi
echo   Bu betik sanal ortami etkinlestirir ve seciminize gore

echo   sesli asistan, masaustu arayuzu ve bulut API sunucusunu

echo   otomatik olarak baslatir.
echo =============================================================

if not exist "%ACTIVATE_CMD%" (
    echo [HATA] Sanal ortam bulunamadi. Lutfen once harman_install.bat betigini calistirin.
    exit /b 1
)

call "%ACTIVATE_CMD%"
if errorlevel 1 (
    echo [HATA] Sanal ortam etkinlestirilemedi.
    exit /b 1
)

if not exist "%PYTHON_CMD%" (
    echo [HATA] Sanal ortamdaki python.exe bulunamadi.
    exit /b 1
)

if not exist "C:\harman" (
    mkdir "C:\harman" >nul 2>&1
)
set "HARMAN_HOME=C:\harman"

echo [BILGI] GPU durumu kontrol ediliyor...
python -c "import torch; print(f'✅ GPU kullanilabilir: {torch.cuda.is_available()} | Cihaz: {torch.device(\'cuda\' if torch.cuda.is_available() else \'cpu\')}')" 2>nul

:MENU
echo.
echo Hangi bilesenler baslatilsin?
echo    [1] Sadece sesli asistan

echo    [2] Sesli asistan + Harman Cloud API

echo    [3] Sesli asistan + Masaustu Paneli + Harman Cloud API
echo    [4] Yalnizca masaustu paneli

echo    [5] Cikis
choice /C 12345 /N /M "Seciminiz: "
if errorlevel 5 goto END
if errorlevel 4 goto START_UI
if errorlevel 3 goto START_ALL
if errorlevel 2 goto START_VOICE_AND_API
if errorlevel 1 goto START_VOICE

goto MENU

:START_API
echo [BILGI] Harman Cloud API baslatiliyor...
start "HarmanCloudAPI" cmd /k "cd /d \"%SCRIPT_DIR%server\" ^&^& \"%PYTHON_CMD%\" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
REM API'nin ayaga kalkmasi icin kisa bir bekleme
timeout /T 3 >nul
goto :EOF

:START_VOICE
echo [BILGI] Sesli asistan baslatiliyor...
"%PYTHON_CMD%" -m assistant.voice

goto END

:START_VOICE_AND_API
call :START_API
echo [BILGI] Sesli asistan baslatiliyor...
"%PYTHON_CMD%" -m assistant.voice
goto END

:START_ALL
call :START_API
echo [BILGI] Masaustu paneli ayri pencerede aciliyor...
start "HarmanDesktop" cmd /k "cd /d \"%SCRIPT_DIR%\" ^&^& \"%PYTHON_CMD%\" -m assistant.ui.desktop_app"

echo [BILGI] Sesli asistan baslatiliyor...
"%PYTHON_CMD%" -m assistant.voice
goto END

:START_UI
echo [BILGI] Masaustu paneli baslatiliyor...
"%PYTHON_CMD%" -m assistant.ui.desktop_app
goto END

:END
echo.
echo [BILGI] Calistirma betigi sonlandi.
endlocal
