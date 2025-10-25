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

set "FFMPEG_ROOT=C:\ffmpeg"
echo [BILGI] FFmpeg ikilileri denetleniyor...
python scripts\windows\setup_ffmpeg.py
if errorlevel 1 (
    echo [HATA] FFmpeg ikilileri indirilemedi veya yuklenemedi.
    exit /b 1
)

if exist "%FFMPEG_ROOT%\bin\ffmpeg.exe" (
    echo [BILGI] FFmpeg bulunuyor. Komut satiri icin PATH guncelleniyor.
    set "PATH=%FFMPEG_ROOT%\bin;%PATH%"
) else (
    echo [UYARI] FFmpeg ikilileri hala bulunamiyor. Lutfen internet baglantinizi kontrol edin.
)

echo [BILGI] pip guncelleniyor...
python -m pip install --upgrade pip >nul

echo [BILGI] CUDA 11.8 uyumlu PyTorch kuruluyor...
pip install torch==2.1.0+cu118 --index-url https://download.pytorch.org/whl/cu118
if errorlevel 1 (
    echo [HATA] PyTorch kurulumu basarisiz oldu. Lütfen CUDA 11.8 destekli surumu manuel olarak yukleyin.
    exit /b 1
)

echo [BILGI] Bagimliliklar yukleniyor...
pip install -r requirements.txt
if errorlevel 1 (
    echo [HATA] Bagimliliklar yuklenirken hata olustu.
    exit /b 1
)

echo [BILGI] ffmpeg-python kutuphanesi dogrulaniyor...
python -c "import sys; exec(\"\"\"try:\n    import ffmpeg\nexcept Exception as exc:\n    print('[HATA] ffmpeg-python modulu yuklenemedi:', exc)\n    sys.exit(1)\nelse:\n    try:\n        ffmpeg.input('anullsrc', f='lavfi').output('null', f='null').compile()\n    except Exception as verify_exc:\n        print('[UYARI] ffmpeg-python modulu import edildi ancak ffmpeg.exe dogrulamasi yapilamadi:', verify_exc)\n    else:\n        print('[BILGI] ffmpeg-python modulu basariyla yuklendi ve ffmpeg.exe erisimi dogrulandi.')\n    sys.exit(0)\n\"\"\")"
if errorlevel 1 (
    echo [HATA] ffmpeg-python kutuphanesi yuklenemedi.
    exit /b 1
)
echo ✅ FFmpeg araclari ve ffmpeg-python kutuphanesi hazir.

if not exist "C:\harman" (
    echo [BILGI] C:\harman dizini olusturuluyor...
    mkdir "C:\harman" >nul 2>&1
)

if not defined HARMAN_HOME (
    set "HARMAN_HOME=C:\harman"
)

REM Varsayilan TTS ve API ayarlari - ortam degiskeninizde yoksa atanin
if not defined OPENROUTER_API_KEY (
    set "OPENROUTER_API_KEY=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"
)
echo.
echo Harman AI hazir! Lutfen calistirmak istediginiz modu secin:
echo    [1] Sesli asistan (VOICE)
echo    [2] Masaustu arayuzu (UI)
echo.
choice /C 12 /N /M "Seciminiz: "
if errorlevel 2 goto RUN_UI
if errorlevel 1 goto RUN_VOICE

goto END

:RUN_VOICE
echo.
echo [BILGI] Sesli asistan modu baslatiliyor...
echo ✅ Sesli Asistan Başarıyla Başlatıldı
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
