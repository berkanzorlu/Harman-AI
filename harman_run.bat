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

set "CONFIG_EXPORT=%TEMP%\harman_env.py"
(
    echo import json
    echo import os
    echo from pathlib import Path
    echo
    echo paths = [
    echo     Path(r"%SCRIPT_DIR%\assistant\config\settings.json"),
    echo ]
    echo harman_home = os.getenv("HARMAN_HOME") or r"C:\\harman"
    echo paths.append(Path(harman_home).expanduser() / "config.json")
    echo discovered = {}
    echo for path in paths:
    echo     if not path.exists():
    echo         continue
    echo     try:
    echo         data = json.loads(path.read_text(encoding="utf-8"))
    echo     except Exception:
    echo         continue
    echo     if isinstance(data, dict):
    echo         api_section = data.get("api_keys") if isinstance(data.get("api_keys"), dict) else {}
    echo         settings_section = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    echo         for key_name, env_name in (("openrouter", "OPENROUTER_API_KEY"), ("gemini", "GEMINI_API_KEY")):
    echo             value = ""
    echo             if api_section:
    echo                 value = api_section.get(key_name, value) or value
    echo             if settings_section:
    echo                 value = settings_section.get(f"{key_name}_api_key", value) or value
    echo             if isinstance(value, str) and value.strip():
    echo                 discovered.setdefault(env_name, value.strip())
    echo for env_name, value in discovered.items():
    echo     print(f"{env_name}={value}")
) >"%CONFIG_EXPORT%"
for /f "usebackq tokens=1,* delims==" %%A in (`"%PYTHON_CMD%" "%CONFIG_EXPORT%"`) do (
    if not defined %%A set "%%A=%%B"
)
del "%CONFIG_EXPORT%" >nul 2>&1

echo [BILGI] GPU durumu kontrol ediliyor...
set "GPU_CHECK=%TEMP%\harman_gpu_check.py"
(
    echo import importlib.util
    echo import subprocess
    echo import sys
    echo
    echo def ensure_torch():
    echo     spec = importlib.util.find_spec("torch")
    echo     if spec is None:
    echo         print("[BILGI] torch modulu bulunamadi, yukleniyor...")
    echo         subprocess.check_call([sys.executable, "-m", "pip", "install", "torch==2.3.0+cu121", "torchvision==0.18.0+cu121", "torchaudio==2.3.0+cu121", "--index-url", "https://download.pytorch.org/whl/cu121"])
    echo
    echo def main():
    echo     try:
    echo         ensure_torch()
    echo         import torch  # type: ignore
    echo     except Exception as exc:  # pragma: no cover
    echo         print(f"[UYARI] torch yuklenemedi: {exc}")
    echo         return
    echo     available = torch.cuda.is_available()
    echo     device = "cuda" if available else "cpu"
    echo     if available:
    echo         print(f"✅ GPU kullanilabilir: {available} | Cihaz: {device}")
    echo     else:
    echo         print("⚠️ GPU bulunamadi, CPU modunda calisacak.")
    echo
    echo if __name__ == "__main__":
    echo     main()
) >"%GPU_CHECK%"
"%PYTHON_CMD%" "%GPU_CHECK%"
del "%GPU_CHECK%" >nul 2>&1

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
