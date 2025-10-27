@echo off
setlocal ENABLEDELAYEDEXPANSION
setlocal ENABLEEXTENSIONS

title Harman AI Kurulum Yardimcisi
echo =============================================================
echo   Harman AI Kurulum Yardimcisi
echo   Bu betik sanal ortami olusturur, bagimliliklari kurar ve

echo   istege bagli olarak bulut API sunucusunu ayarlar.
echo =============================================================

set "VENV_DIR=.venv"
set "PYTHON_CMD=python"

where %PYTHON_CMD% >nul 2>&1
if errorlevel 1 (
    echo [HATA] Python bulunamadi. Lutfen Python 3.10+ kurun ve PATH'e ekleyin.
    exit /b 1
)

echo [BILGI] Sanal ortam denetleniyor...
if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo [BILGI] Sanal ortam olusturuluyor: %VENV_DIR%
    %PYTHON_CMD% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [HATA] Sanal ortam olusturulamadi.
        exit /b 1
    )
) else (
    echo [BILGI] Var olan sanal ortam kullanilacak.
)

set "ACTIVATE_CMD=%VENV_DIR%\Scripts\activate.bat"

if not exist "%ACTIVATE_CMD%" (
    echo [HATA] Sanal ortam aktivasyon betigi bulunamadi (%ACTIVATE_CMD%).
    exit /b 1
)

call "%ACTIVATE_CMD%"
if errorlevel 1 (
    echo [HATA] Sanal ortam etkinlestirilemedi.
    exit /b 1
)

set "PYTHON_CMD=python"

echo [BILGI] FFmpeg ikilileri denetleniyor...
python scripts\windows\setup_ffmpeg.py
if errorlevel 1 (
    echo [HATA] FFmpeg ikilileri indirilemedi veya yuklenemedi.
    exit /b 1
)

set "FFMPEG_ROOT=C:\ffmpeg"
if exist "%FFMPEG_ROOT%\bin\ffmpeg.exe" (
    set "PATH=%FFMPEG_ROOT%\bin;%PATH%"
)

echo [BILGI] pip guncelleniyor...
%PYTHON_CMD% -m pip install --upgrade pip >nul

if not defined CUDA_TOOLKIT (
    echo [BILGI] CUDA 11.8 uyumlu PyTorch kuruluyor...
    %PYTHON_CMD% -m pip install torch==2.1.0+cu118 --index-url https://download.pytorch.org/whl/cu118
    if errorlevel 1 (
        echo [UYARI] PyTorch kurulumu basarisiz. Lutfen CUDA kurulumunuzu dogrulayin.
    ) else (
        set "CUDA_TOOLKIT=1"
    )
)

echo [BILGI] Harman AI bagimliliklari yukleniyor...
%PYTHON_CMD% -m pip install -r requirements.txt
if errorlevel 1 (
    echo [HATA] Bagimlilik kurulumu basarisiz oldu.
    exit /b 1
)

echo [BILGI] ffmpeg-python modulu dogrulaniyor...
python -c "import sys;\ntry:\n    import ffmpeg\nexcept Exception as exc:\n    print('[HATA] ffmpeg-python modulu yuklenemedi:', exc); sys.exit(1)\nelse:\n    try:\n        ffmpeg.input('anullsrc', f='lavfi').output('null', f='null').compile()\n    except Exception as verify_exc:\n        print('[UYARI] ffmpeg-python modulu import edildi fakat ffmpeg.exe dogrulamasi basarisiz oldu:', verify_exc)\n    else:\n        print('[BILGI] ffmpeg-python ve ffmpeg.exe erisimi dogrulandi.');\n    sys.exit(0)"
if errorlevel 1 (
    echo [HATA] ffmpeg-python dogrulamasi tamamlanamadi.
    exit /b 1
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

choice /M "Bulut API sunucusu icin kurulumu hemen baslatmak ister misiniz?" /C YN
if errorlevel 2 goto INSTALL_DONE

pushd server
python server_setup.py
if errorlevel 1 (
    echo [UYARI] Bulut API kurulumunda bir sorun olustu. Daha sonra server\server_setup.py komutunu elle calistirabilirsiniz.
)
popd

:INSTALL_DONE
echo.
echo ✅ Kurulum tamamlandi. Artik Harman AI'yi calistirmak icin `harman_run.bat` betigini kullanabilirsiniz.
echo.
pause
endlocal
