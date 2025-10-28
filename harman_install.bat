@echo off
setlocal ENABLEEXTENSIONS

rem =============================================================
rem   Harman AI Kurulum Yardimcisi
rem   Bu betik sanal ortami olusturur, bagimliliklari kurar ve
rem   istege bagli olarak bulut API sunucusunu ayarlar.
rem =============================================================

title Harman AI Kurulum Yardimcisi
echo =============================================================
echo   Harman AI Kurulum Yardimcisi
echo   Bu betik sanal ortami olusturur, bagimliliklari kurar ve
echo   istege bagli olarak bulut API sunucusunu ayarlar.
echo =============================================================

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" (
    set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
)
cd /d "%SCRIPT_DIR%"

set "VENV_DIR=%SCRIPT_DIR%\.venv"
set "VENV_SCRIPTS=%VENV_DIR%\Scripts"
set "ACTIVATE_CMD=%VENV_SCRIPTS%\activate.bat"

set "PYTHON_EXE="
for /f "delims=" %%I in ('where python 2^>nul') do (
    set "PYTHON_EXE=%%~fI"
    goto :python_found
)

echo [HATA] Python bulunamadi. Lutfen Python 3.10+ kurun ve PATH'e ekleyin.
goto :fail

:python_found
if "%PYTHON_EXE%"=="" goto :fail

echo [BILGI] Sanal ortam denetleniyor...
if exist "%VENV_SCRIPTS%\python.exe" goto :venv_ready

echo [BILGI] Sanal ortam olusturuluyor: %VENV_DIR%
"%PYTHON_EXE%" -m venv "%VENV_DIR%"
if errorlevel 1 goto :fail

:venv_ready
if exist "%ACTIVATE_CMD%" goto :activate_venv
echo [HATA] Sanal ortam aktivasyon betigi bulunamadi: %ACTIVATE_CMD%
goto :fail

:activate_venv
call "%ACTIVATE_CMD%"
if errorlevel 1 goto :fail

set "PYTHON_CMD=%VENV_SCRIPTS%\python.exe"

echo [BILGI] FFmpeg ikilileri denetleniyor...
"%PYTHON_CMD%" "%SCRIPT_DIR%\scripts\windows\setup_ffmpeg.py"
if errorlevel 1 goto :fail

set "FFMPEG_ROOT=C:\ffmpeg"
if exist "%FFMPEG_ROOT%\bin\ffmpeg.exe" set "PATH=%FFMPEG_ROOT%\bin;%PATH%"

echo [BILGI] pip guncelleniyor...
"%PYTHON_CMD%" -m pip install --upgrade pip >nul

echo [BILGI] CUDA 12.1 uyumlu PyTorch ve Torchvision/Torchaudio paketleri kuruluyor...
"%PYTHON_CMD%" -m pip install --upgrade --force-reinstall torch==2.3.0+cu121 torchvision==0.18.0+cu121 torchaudio==2.3.0+cu121 --index-url https://download.pytorch.org/whl/cu121
if errorlevel 1 echo [UYARI] PyTorch paketleri yuklenemedi. Lutfen CUDA kurulumunuzu dogrulayin.

echo [BILGI] GPU ivmeli konusma modulleri guncelleniyor...
"%PYTHON_CMD%" -m pip install --no-cache-dir --upgrade --force-reinstall ctranslate2==4.4.0 faster-whisper==1.0.3 av==12.2.0
if errorlevel 1 echo [UYARI] Konusma modulleri tam olarak yuklenemedi. Lutfen kurulumu tamamladiktan sonra bagimliliklari kontrol edin.

echo [BILGI] Harman AI bagimliliklari yukleniyor...
"%PYTHON_CMD%" -m pip install -r "%SCRIPT_DIR%\requirements.txt"
if errorlevel 1 goto :fail

echo [BILGI] ffmpeg-python modulu dogrulaniyor...
"%PYTHON_CMD%" "%SCRIPT_DIR%\scripts\windows\verify_ffmpeg.py"
if errorlevel 1 goto :fail

echo.
echo [BILGI] Varsayilan ortam degiskenleri atanacak.
if not defined OPENROUTER_API_KEY (
    set "OPENROUTER_API_KEY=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"
    echo [BILGI] OPENROUTER_API_KEY gecici olarak varsayilan degerle ayarlandi. .env dosyanizda guncelleyebilirsiniz.
)
if not defined GEMINI_API_KEY (
    set "GEMINI_API_KEY=AIzaSyBQAEcBR-R0XEAbwmRh-ZyIoqrysojdkgE"
    echo [BILGI] GEMINI_API_KEY gecici olarak varsayilan degerle ayarlandi. .env dosyanizda guncelleyebilirsiniz.
)

:check_harman_dir
if exist "C:\harman" goto :ask_cloud
mkdir "C:\harman" >nul 2>&1

:ask_cloud
choice /C YN /M "Bulut API sunucusu icin kurulumu hemen baslatmak ister misiniz?"
if errorlevel 2 goto :install_done

pushd "%SCRIPT_DIR%\server"
"%PYTHON_CMD%" server_setup.py
if errorlevel 1 echo [UYARI] Bulut API kurulumunda bir sorun olustu. Daha sonra server\server_setup.py komutunu elle calistirabilirsiniz.
popd

:install_done
echo.
echo ✅ Kurulum tamamlandi. Artik Harman AI'yi calistirmak icin `harman_run.bat` betigini kullanabilirsiniz.
echo.
pause
endlocal
goto :eof

:fail
echo.
echo [HATA] Kurulum tamamlanamadi. Ayrintilar icin yukaridaki mesajlari kontrol edin.
pause
endlocal
exit /b 1
