# Harman AI Sesli Asistan

Harman AI, Windows bilgisayarlarda klavye ve fareye dokunmadan çalışabilmenizi sağlayan Jarvis tarzı bir masaüstü asistanıdır. Tek bir Python çekirdeği üzerine kurulu asistan; sesli komutlar, otomasyon araçları, öğrenen hafıza, geliştirici portalı ve isteğe bağlı masaüstü paneli ile çalışır. Depodaki tüm özellikler `assistant/` klasöründe toplanmıştır ve sesli mod varsayılandır.

## Dizin Yapısı

```
assistant/             # Sesli asistan çekirdeği, komutlar ve öğrenme modülleri
modules/               # Ortak STT/TTS yardımcıları (faster-whisper, XTTS vb.)
audio/                 # Barge-in ve oynatma yardımcıları
server/                # FastAPI tabanlı lisans + hafıza servisi ve yönetim portalı
client/                # Lisans/memory senkronizasyonu için istemci sarmalayıcıları
scripts/windows/       # Windows'a özel yardımcı komutlar (FFmpeg kurulumu vb.)
packaging/             # PyInstaller giriş noktaları
harman_install.bat     # Tek seferlik kurulum betiği
harman_run.bat         # Asistanı (ve opsiyonel servisleri) başlatan betik
```

`harman_ai/` gibi eski klasörler kaldırılmıştır; tüm özellikler tek bir asistan çatısı altında birleşmiştir.

## Başlıca Özellikler

- **Sesli Komut Çekirdeği:** `assistant.voice` ve `assistant.core` modülleri doğal Türkçe komutları XTTS v2 konuşma sentezi ve faster-whisper (CTranslate2 GPU) altyapısıyla işler.
- **Windows Otomasyonu:** Dosya işlemleri, uygulama başlatma/kapatma, medya ve sistem ayarları (`assistant/automation/*`).
- **Web & Görsel İşlemler:** YouTube araması, resmi site açma, OCR ve ekran hedefleme (`assistant.automation.web`, `assistant.automation.vision`).
- **Öğrenme ve Hafıza:** Başarısız görevlerden ders çıkaran öğrenme döngüsü ve kalıcı bilgi deposu (`assistant/learning/*`, `C:\harman\knowledge.json`).
- **Geliştirici Portalı:** `server/app/web` altındaki yönetim arayüzüyle lisanslar, self-update izinleri ve hafıza kayıtları yönetilir.
- **Masaüstü Paneli:** `assistant.ui.desktop_app` koyu temalı CustomTkinter kontrol panelini sağlar.

## Önkoşullar

- Windows 10/11
- Python 3.10 veya 3.11 (PATH'e eklenmiş olmalı)
- CUDA 12.1 sürücülü NVIDIA GPU (XTTS ve faster-whisper için önerilir)
- İnternet bağlantısı (OpenRouter ve model indirmeleri için)

## 1. Kurulum (harman_install.bat)

1. Depo klasöründe Komut İstemi veya PowerShell açın.
2. `harman_install.bat` dosyasını çalıştırın.

Betik aşağıdaki adımları otomatik gerçekleştirir:

- `.venv` sanal ortamını oluşturur ve etkinleştirir.
- FFmpeg ikililerini indirip doğrular (`scripts/windows/setup_ffmpeg.py`).
- CUDA 12.1 uyumlu PyTorch, Coqui XTTS, faster-whisper ve diğer bağımlılıkları yükler (`requirements.txt`).
- Varsayılan OpenRouter API anahtarını tanımlar (daha sonra `.env` ile değiştirebilirsiniz).
- İsteğe bağlı olarak `server/server_setup.py` kurulum sihirbazını çağırarak MySQL bağlantısını, `.env` dosyasını ve alembic migrasyonlarını tamamlar.

Kurulum bittiğinde komut satırında “✅ Kurulum tamamlandı” mesajını görürsünüz.

## 2. Çalıştırma (harman_run.bat)

`harman_run.bat` betiği sanal ortamı etkinleştirip istediğiniz bileşenleri başlatır:

1. Betiği çalıştırın.
2. Açılan menüden seçiminizi yapın:
   - **[1] Sadece sesli asistan** – `assistant.voice` modunu mevcut terminalde çalıştırır.
   - **[2] Sesli asistan + Harman Cloud API** – arka planda FastAPI sunucusunu (uvicorn) başlatır ve ardından sesli mod açılır.
   - **[3] Sesli asistan + Masaüstü Paneli + Harman Cloud API** – geliştirici portalı ve CustomTkinter paneli ayrı pencerelerde açılır, sesli döngü terminalde devam eder.
   - **[4] Yalnızca masaüstü paneli** – CustomTkinter paneli tek başına başlar.
   - **[5] Harman Cloud API kurulumu** – aynı terminalde etkileşimli `server_setup.py` sihirbazını çalıştırır.

Betiğin başında GPU durumu özetlenir. API ve panel yeni komut istemi pencerelerinde açılır; ana pencere sesli döngüye ayrılır. Çıkmak için `Ctrl+C` kullanabilirsiniz.

## 3. Geliştirici Portalı ve Lisans Yönetimi

Kurulum sırasında `server/server_setup.py` çalıştırmadıysanız, menüdeki **[5]** seçeneğini kullanabilir veya aşağıdaki komutlarla elle devreye alabilirsiniz:

```bat
cd server
..\.venv\Scripts\activate
python server_setup.py
```

Sihirbaz MySQL bağlantısını doğrular, `.env` dosyasını üretir, alembic migrasyonlarını çalıştırır ve ilk yönetici hesabını oluşturur. Kurulum çıktısında yönetici kullanıcı adı/şifresi görüntülenir. Portal `http://127.0.0.1:8000/admin/login` adresinde yayınlanır ve yalnızca geliştirici erişimine açıktır.

Giriş yaptıktan sonra yeni yan menüden şu modüllere erişebilirsiniz:

- **Genel Bakış:** Kullanıcı, lisans ve hafıza istatistikleri ile son olaylar.
- **Lisanslama:** Anahtar oluşturma, düzenleme, silme; kullanıcı ataması, cihaz limiti ve süre yönetimi.
- **Kullanıcılar:** Hesap oluşturma/silme, parola güncelleme, self-update ve admin izinleri, aktif/pasif durum kontrolleri.
- **Hafıza:** Kullanıcı ve global hafıza kayıtlarını filtreleyip JSON içerikleri düzenleme veya silme.
- **Günlükler:** Lisans doğrulamaları, cihaz kayıtları ve geliştirici işlemleri dahil olmak üzere ayrıntılı olay geçmişi.
- **Geliştirici Ayarları:** Bakım modu, yasaklı kelime/işlem listesi, global duyuru mesajı, kullanılacak planlayıcı motoru (LLaMA Maverick veya Gemini) ve ilgili OpenRouter / Gemini API anahtarları. Bu ayarlar istemciler tarafından `GET /v1/config/assistant` uç noktası üzerinden otomatik çekilir.

Lisanslar için süre (gün) alanını doldurduğunuzda bitiş tarihinde statü otomatik `expired` olur ve istemci tarafında “Lisans süreniz sona ermiştir.” mesajı gösterilir.

Deneme modu isteği doğrudan bulut API'sine kaydedilir; istemci tarafında “Deneme sürümü” seçildiğinde `POST /v1/license/trial` çağrılır ve 30 günlük bir lisans oluşturulur. Süre dolduğunda istemci yeniden lisans isteyecektir.

## 4. Önemli Çalışma Dizinleri

- **C:\harman** – Asistanın kalıcı hafızası (`knowledge.json`), logları (`logs\*`), öz-gelişim yedekleri ve tasarım çıktıları burada tutulur.
- **.venv** – Windows betikleri tarafından kullanılan Python sanal ortamı.
- **server/.env** – Cloud API yapılandırması; MySQL bağlantısı ve JWT sırrı burada saklanır.

## 5. Faydalı Komutlar

```bat
:: Sesli asistanı elle başlatmak
.\.venv\Scripts\activate
python -m assistant.voice

:: Masaüstü panelini başlatmak
python -m assistant.ui.desktop_app

:: Cloud API sunucusunu başlatmak
cd server
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 6. Sorun Giderme

- **CUDA bulunamadı:** NVIDIA sürücünüzü, CUDA 12.1 toolkit ve cuDNN kurulumunu doğrulayın. `harman_run.bat` başlangıcındaki GPU çıktısına bakın.
- **faster-whisper modül hataları:** `pip install -r requirements.txt` komutu ile bağımlılıkları tekrar kurun; gerekirse `CTranslate2` CUDA dosyalarının PATH'te olduğundan emin olun.
- **FFmpeg eksik:** `scripts/windows/setup_ffmpeg.py` betiği `C:\ffmpeg` dizinine ikilileri indirir. Elle kurulum yaptıysanız aynı dizini ve PATH ayarlarını koruyun.
- **Portal oturumu düşüyor:** `server/server_setup.py` sonrasında oluşturulan admin hesabıyla giriş yapın; tarayıcıda üçüncü parti çerezlerine izin verin.

## 7. Lisans ve Katkı

Bu depo geliştirici ön izleme niteliğindedir. Katkı sağlamak isterseniz Pull Request açmadan önce yeni özellikleri `assistant/` altında konumlandırmanız ve `harman_run.bat` ile çalışabildiğini doğrulamanız gerekir.

