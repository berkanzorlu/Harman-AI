@echo off
setlocal ENABLEEXTENSIONS

rem =============================================================
rem  HARMAN AI BASLATMA PANELI
rem =============================================================

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
cd /d "%SCRIPT_DIR%"

set "VENV_DIR=%SCRIPT_DIR%\.venv"
set "VENV_SCRIPTS=%VENV_DIR%\Scripts"
set "ACTIVATE_CMD=%VENV_SCRIPTS%\activate.bat"
set "PYTHON_CMD=%VENV_SCRIPTS%\python.exe"

if not exist "%ACTIVATE_CMD%" (
    echo [HATA] Sanal ortam bulunamadi. Lutfen once harman_install.bat betigini calistirin.
    goto fail
)

call "%ACTIVATE_CMD%"
if errorlevel 1 (
    echo [HATA] Sanal ortam etkinlestirilemedi.
    goto fail
)

if not exist "%PYTHON_CMD%" (
    echo [HATA] Sanal ortam icindeki python.exe bulunamadi: %PYTHON_CMD%
    goto fail
)

if not exist "C:\\harman" (
    mkdir "C:\\harman" >nul 2>&1
)
set "HARMAN_HOME=C:\\harman"

title Harman AI Baslatma Paneli
echo =============================================================
echo   Harman AI Baslatma Yardimcisi
echo   Bu betik sanal ortami etkinlestirir ve seciminize gore
echo   sesli asistan, masaustu arayuzu ve bulut API sunucusunu
echo   otomatik olarak baslatir.
echo =============================================================

set "CONFIG_EXPORT=%TEMP%\harman_env.txt"
"%PYTHON_CMD%" "%SCRIPT_DIR%\scripts\windows\export_env.py" "%SCRIPT_DIR%" >"%CONFIG_EXPORT%"
if errorlevel 1 (
    echo [UYARI] API anahtarlari otomatik yuklenemedi.
) else (
    for /f "usebackq tokens=1,* delims==" %%A in ("%CONFIG_EXPORT%") do (
        if not "%%A"=="" set "%%A=%%B"
    )
)
del "%CONFIG_EXPORT%" >nul 2>&1
if not defined HARMAN_LICENSE_URL set "HARMAN_LICENSE_URL=http://127.0.0.1:8000/"

echo [BILGI] GPU durumu kontrol ediliyor...
"%PYTHON_CMD%" "%SCRIPT_DIR%\scripts\windows\gpu_check.py"

timeout /T 1 >nul
echo.

set "USE_SET_P="
if defined POWERSHELL_DISTRIBUTION_CHANNEL set "USE_SET_P=1"

:MENU
echo Hangi bilesenler baslatilsin?
echo    [1] Sadece sesli asistan
echo    [2] Sesli asistan + Harman Cloud API
echo    [3] Sesli asistan + Masaustu Paneli + Harman Cloud API
echo    [4] Yalnizca masaustu paneli
echo    [5] Harman Cloud API kurulumu
echo    [6] Cikis
if defined USE_SET_P (
    set "MENU_OPTION="
    set /p "MENU_OPTION=Seciminiz (1-6): "
    if "%MENU_OPTION%"=="6" goto END
    if "%MENU_OPTION%"=="5" goto SETUP_API
    if "%MENU_OPTION%"=="4" goto START_UI
    if "%MENU_OPTION%"=="3" goto START_ALL
    if "%MENU_OPTION%"=="2" goto START_VOICE_AND_API
    if "%MENU_OPTION%"=="1" goto START_VOICE
) else (
    choice /C 123456 /N /M "Seciminiz: "
    if errorlevel 6 goto END
    if errorlevel 5 goto SETUP_API
    if errorlevel 4 goto START_UI
    if errorlevel 3 goto START_ALL
    if errorlevel 2 goto START_VOICE_AND_API
    if errorlevel 1 goto START_VOICE
)
goto MENU

:SETUP_API
echo [BILGI] Harman Cloud API kurulumu baslatiliyor...
"%PYTHON_CMD%" "%SCRIPT_DIR%\server\server_setup.py"
echo.
goto MENU

:START_API
echo [BILGI] Harman Cloud API baslatiliyor...
start "HarmanCloudAPI" cmd /k call "%ACTIVATE_CMD%" ^&^& cd /d "%SCRIPT_DIR%\server" ^&^& "%PYTHON_CMD%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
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
start "HarmanDesktop" cmd /k call "%ACTIVATE_CMD%" ^&^& cd /d "%SCRIPT_DIR%" ^&^& "%PYTHON_CMD%" -m assistant.ui.desktop_app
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
pause
endlocal
goto :eof

:fail
echo.
echo [HATA] Calistirma baslatilamadi. Lutfen kurulum adimlarini dogrulayin.
pause
endlocal
exit /b 1
