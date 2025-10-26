@echo off
setlocal ENABLEDELAYEDEXPANSION

REM ===== Harman AI Cloud Server Baslatma Betigi =====
set "VENV_DIR=.venv"
set "PYTHON_CMD=python"
set "UVICORN_CMD=uvicorn"
set "APP_IMPORT=server.app.main:app"

where %PYTHON_CMD% >nul 2>&1
if errorlevel 1 (
    echo [HATA] Python PATH'te bulunamadi. Lutfen Python 3.10/3.11 yukleyip tekrar deneyin.
    exit /b 1
)

if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo [BILGI] Sanal ortam bulunamadi, olusturuluyor...
    %PYTHON_CMD% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [HATA] Sanal ortam olusturulamadı.
        exit /b 1
    )
)

call "%VENV_DIR%\Scripts\activate"
if errorlevel 1 (
    echo [HATA] Sanal ortam etkinlestirilemedi.
    exit /b 1
)

if not exist server\database mkdir server\database >nul 2>&1
if not exist server\database\license.db (
    echo [BILGI] Lisans veritabanı olusturuluyor...
    python -m server.scripts.install_database
)

if exist "%CD%\server\.env" (
    echo [BILGI] server/.env dosyasi yukleniyor.
) else (
    echo [UYARI] server/.env bulunamadi. Varsayılan .env.example'i kopyalamayi unutmayin.
)

if "%1"=="--prod" (
    set "UVICORN_ARGS=--host 0.0.0.0 --port 8000 --workers 2"
) else (
    set "UVICORN_ARGS=--reload --host 127.0.0.1 --port 8000"
)

echo [BILGI] Harman Cloud API baslatiliyor (%UVICORN_ARGS%)...
%UVICORN_CMD% %APP_IMPORT% %UVICORN_ARGS%

endlocal
