@echo off
setlocal ENABLEEXTENSIONS

title Harman AI Kurulum Yardimcisi
echo =============================================================
echo   Harman AI Kurulum Yardimcisi
echo   Bu betik sanal ortami olusturur, bagimliliklari kurar ve
echo   istege bagli olarak bulut API sunucusunu ayarlar.
echo =============================================================

set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

set "VENV_DIR=%SCRIPT_DIR%\.venv"
set "ACTIVATE_CMD=%VENV_DIR%\Scripts\activate.bat"

set "PYTHON_EXE="
for /f "delims=" %%I in ('where python 2^>nul') do (
    set "PYTHON_EXE=%%~fI"
    goto :python_found
)
echo [HATA] Python bulunamadi. Lutfen Python 3.10+ kurun ve PATH'e ekleyin.
goto :fail

:python_found
echo [BILGI] Sanal ortam denetleniyor...
if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo [BILGI] Sanal ortam olusturuluyor: %VENV_DIR%
    "%PYTHON_EXE%" -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [HATA] Sanal ortam olusturulamadi.
        goto :fail
    )
) else (
    echo [BILGI] Var olan sanal ortam kullanilacak.
)

if not exist "%ACTIVATE_CMD%" (
    echo [HATA] Sanal ortam aktivasyon betigi bulunamadi (%ACTIVATE_CMD%).
    goto :fail
)

call "%ACTIVATE_CMD%"
if errorlevel 1 (
    echo [HATA] Sanal ortam etkinlestirilemedi.
    goto :fail
)

set "PYTHON_CMD=%VENV_DIR%\Scripts\python.exe"
set "PIP_CMD=%PYTHON_CMD% -m pip"

echo [BILGI] FFmpeg ikilileri denetleniyor...
"%PYTHON_CMD%" scripts\windows\setup_ffmpeg.py
if errorlevel 1 (
    echo [HATA] FFmpeg ikilileri indirilemedi veya yuklenemedi.
    goto :fail
)

set "FFMPEG_ROOT=C:\ffmpeg"
if exist "%FFMPEG_ROOT%\bin\ffmpeg.exe" (
    set "PATH=%FFMPEG_ROOT%\bin;%PATH%"
)

echo [BILGI] pip guncelleniyor...
"%PYTHON_CMD%" -m pip install --upgrade pip >nul

echo [BILGI] CUDA 11.8 uyumlu PyTorch kuruluyor...
"%PYTHON_CMD%" -m pip install torch==2.1.0+cu118 --index-url https://download.pytorch.org/whl/cu118
if errorlevel 1 (
    echo [UYARI] PyTorch kurulumu basarisiz. Lutfen CUDA kurulumunuzu dogrulayin.
)

echo [BILGI] Harman AI bagimliliklari yukleniyor...
"%PYTHON_CMD%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [HATA] Bagimlilik kurulumu basarisiz oldu.
    goto :fail
)

echo [BILGI] ffmpeg-python modulu dogrulaniyor...
"%PYTHON_CMD%" -c "import sys\ntry:\n    import ffmpeg\nexcept Exception as exc:\n    print('[HATA] ffmpeg-python modulu yuklenemedi:', exc); sys.exit(1)\nelse:\n    try:\n        ffmpeg.input('anullsrc', f='lavfi').output('null', f='null').compile()\n    except Exception as verify_exc:\n        print('[UYARI] ffmpeg-python modulu import edildi fakat ffmpeg.exe dogrulamasi basarisiz oldu:', verify_exc)\n    else:\n        print('[BILGI] ffmpeg-python ve ffmpeg.exe erisimi dogrulandi.');\n    sys.exit(0)"
if errorlevel 1 (
    echo [HATA] ffmpeg-python dogrulamasi tamamlanamadi.
    goto :fail
)

echo.
echo [BILGI] Varsayilan ortam degiskenleri atanacak.
if not defined OPENROUTER_API_KEY (
    set "OPENROUTER_API_KEY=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"
    echo [BILGI] OPENROUTER_API_KEY gecici olarak varsayilan degerle ayarlandi. .env dosyanizda guncelleyebilirsiniz.
)

if not exist "C:\harman" (
    mkdir "C:\harman" >nul 2>&1
)

choice /C YN /M "Bulut API sunucusu icin kurulumu hemen baslatmak ister misiniz?"
if errorlevel 2 goto :install_done

pushd server
"%PYTHON_CMD%" server_setup.py
if errorlevel 1 (
    echo [UYARI] Bulut API kurulumunda bir sorun olustu. Daha sonra server\server_setup.py komutunu elle calistirabilirsiniz.
)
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
