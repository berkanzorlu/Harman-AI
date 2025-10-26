# Harman AI Masaüstü Asistanı

Jarvis benzeri, Windows işletim sisteminin tamamını sesli veya metin tabanlı komutlarla yönetebilmeyi hedefleyen modüler bir yapay zeka asistanı için Python temelli bir prototip.

## HARMAN AI SUPREME Mimari Özeti

`Harman AI Supreme` adıyla güncellenen sürüm, var olan Python çekirdeğini tam ekran C# WPF arayüzü ve C++ sistem ajanı ile birleştiren üç katmanlı bir mimari sunar. Yeni depo dizin yapısı şu biçimdedir:

```
/harman_ai
├─ core/                 # Python orkestratörü, konuşma, otomasyon, öğrenme
├─ ui/HarmanAISupreme/   # WPF (MahApps.Metro) arayüzü, tam ekran + dock modları
├─ agent/                # C++17 Windows servis ajanı
├─ schemas/              # gRPC / Protobuf tanımları
├─ installer/            # Inno Setup paket şablonu
└─ tests/                # Birim testleri
```

- **Python Çekirdeği (`harman_ai/core`)** mevcut `assistant` modüllerini sarmalayan orkestratörler içerir. `HarmanOrchestrator` sınıfı sesli döngüyü başlatır, `core/speech` paketindeki sarmalayıcılar Faster-Whisper ve XTTS entegrasyonunu sağlar.
- **WPF Arayüzü (`harman_ai/ui/HarmanAISupreme`)** MahApps.Metro tabanlı koyu temalı bir kontrol merkezinin ve kompakt dock görünümünün temel iskeletini içerir.
- **C++ Sistem Ajanı (`harman_ai/agent`)** düşük seviyeli pencere ve işlem kontrolleri için Windows servis katmanının başlangıç noktasıdır.
- **gRPC Şemaları (`harman_ai/schemas`)** Python çekirdeği ile WPF istemcisi arasındaki iletişim sözleşmesini tanımlar.
- **Installer (`harman_ai/installer`)** Windows dağıtımı için Inno Setup senaryosunu barındırır.

Yeni katmanlar mevcut `assistant` paketindeki özellikleri kullanır; böylece önceki otomasyon, öğrenme ve ses bileşenleri korunurken gelecekteki WPF ve C++ geliştirmeleri için sabit bir başlangıç noktası elde edilir.

> **Not:** Depoda bulunan kod bileşenleri mimariyi ve entegrasyon noktalarını sunar. Gerçek Windows otomasyonu ve sesli etkileşim için belirtilen üçüncü parti kütüphanelerin kurulması ve gerekli API anahtarlarının tanımlanması gerekir.

## Özellikler

- 🎯 **Komut Yöneticisi** – `JarvisAssistant` sınıfı, sesli planlayıcının ürettiği komutları çalıştıran genişletilebilir çekirdektir.
- 🗂️ **Dosya Yönetimi** – Dosya arama, geri dönüşüm kutusuna taşıma, kalıcı silme ve şablon üretimi (`assistant.automation.files`).
- 📁 **Akıllı Yol Çözümleme** – "Masaüstü" veya "Belgeler" gibi doğal ifadeleri gerçek kullanıcı klasörlerine dönüştürür.
- 🪟 **Uygulama Kontrolü** – Windows üzerinde uygulama açma/kapatma (`assistant.automation.apps`).
- 📊 **Excel Otomasyonu** – `openpyxl` tabanlı hücre ve tablo yazma yardımcıları (`assistant.automation.excel`).
- 🌐 **Web Otomasyonu** – Resmi siteleri bulup açma, Google araması ve doğrudan YouTube arama/videolarını listeleme (`assistant.automation.web`).
- 🎛️ **Medya & Sistem Kontrolleri** – Medya tuşları, ses seviyesi, yeniden başlatma zamanlayıcısı ve PowerShell komutları (`assistant.automation.system`).
- 🔈 **Sistem Sesi Yönetimi** – pycaw ile ses seviyesini yüzdelik olarak ayarlama veya artırıp azaltma (`assistant.automation.system`).
- 🖱️ **Fare & ⌨️ Klavye Komutları** – PyAutoGUI ile fare hareketi, tıklama, kaydırma ve klavye kısayollarını sesle tetikleme (`assistant.automation.system`).
- 🎶 **Spotify Entegrasyonu** – Masaüstü uygulamasını yerel kısayollarla açar, oynatır/durdurur, parça atlar, favori ekler ve çalan şarkıyı öğrenmeye çalışır (`assistant.automation.spotify`).
- 🎨 **Görsel Tasarım** – OpenRouter yönlendirmeli logo tasarımı üretir ve çıktıları kalıcı tasarım klasörüne kaydeder (`assistant.automation.design`).
- 🧠 **Öğrenen Hafıza** – Başarısız komutlarda uygulama yollarını veya çok adımlı çözümleri keşfeder; yeni komut dizilerini ve kullanıcı tercihlerini Windows'ta `C:\harman\knowledge.json`, diğer ortamlarda ise depo kökündeki `harman_data/knowledge.json` dosyasında saklar (`assistant.learning`).
- 🧪 **Kendini Geliştirme Atölyesi** – `self_guncelle` komutu ile Harman kendi kod tabanına Python parçacıkları uygulayabilir, güncellemeleri aynı kalıcı dizindeki `self-updates` klasörüne kaydedip her başlangıçta yeniden yükler.
- 🧾 **Log & Debug Modu** – `debug_ac`, `debug_kapat` ve `debug_durum` komutları ayrıntılı logları açıp kapatır; çıktı hem konsola hem de depo içindeki `assistant/logs/debug.log` dosyasına yazılır.
- 🗣️ **Konuşma Hafızası** – Önceki diyalogları ve sonuçlarını hatırlayıp “ne konuşmuştuk” gibi sorulara özet verir, kişisel hitap tercihlerinizi saklar (`assistant.learning.conversation`).
- ⚡ **OpenRouter Tabanlı Öğrenme** – Bilinmeyen görevlerde Maverick planlayıcısı yeni komut dizileri veya PowerShell talimatları üretip kalıcı hafızaya ekler.
- 🔊 **Sesli Etkileşim Arayüzleri** – Coqui XTTS v2 tabanlı çok dilli konuşma sentezi, barge-in destekli `audio.tts_player` + `audio.mic_vad_monitor` bileşenleri ve duygusal ton seçimi (`assistant.speech`, `assistant.controller`).
- 🪟 **Durum Pop-up'ı** – Sesli oturumlar boyunca ekranın sağ üstünde "Harman sizi dinliyor", "Düşünüyor…", "İşlem uygulanıyor…" gibi gerçek zamanlı durum kartları gösterir (`assistant/ui/status_popup.py`, `assistant/voice.py`).
- 🖥️ **Masaüstü Kontrol Paneli** – CustomTkinter tabanlı yeni arayüz; koyu temalı neon vurgular, durum widget'ları ve tüm özelliklerin tek panelden yönetimi (`assistant/ui/desktop_app.py`).
- 🧰 **Ses Modunda Oto-Gelişim Motoru** – Sesli oturumlar sırasında kaynak kodu tarayıp başarısız komutlardan ders çıkarır, gerekirse yeni yardımcı modüller üretir ve sürüm numarasını günceller (`assistant/self_improvement_engine.py`).
- 🗣️ **Duygu Odaklı Diyalog** – OpenRouter planlayıcısının ürettiği doğal konuşmalar ve duygusal tepkilerle sohbet hissi (`assistant.voice`).
- 👁️‍🗨️ **Ekran Analizi & Çeviri** – Anlık ekran görüntüsünü OCR ile okuyup Türkçe'ye çevirebilir, son analizleri tekrar hatırlatır (`assistant.automation.vision`).
- 👆 **Ekran Üzerinde Hedefleme** – OCR çıktıları veya referans görsellerle eşleşip istenen metin/ikon üzerine tıklayabilir (`assistant.automation.vision`).
- 🔁 **Başarısız Komutlarda Geri Bildirim** – Harman görevi tamamlayamadığında nedenini bildirir, izin alırsa araştırıp yeniden dener ve öğrendiğini kaydeder (`assistant.voice`).
- 🤖 **OpenRouter Planlayıcısı** – Doğal dil komutlarını komut setine dönüştürmek için Llama 4 Maverick entegrasyonu (`assistant.ai`).
- 🖼️ **OCR** ve 📄 **PDF** gibi isteğe bağlı eklentiler (`assistant.plugins`).

### Otomatik Öz-Gelişim ve Raporlar

- Sesli mod aktifken `assistant/self_improvement_engine.py` arka planda çalışır; `voice_mode_active` bayrağı kapandığında otomatik olarak durur.
- Kod analizi sonuçları `C:\harman\logs\self_diagnostics_report.txt` (veya `harman_data/logs/self_diagnostics_report.txt`) dosyasına zaman damgalı olarak eklenir.
- Öğrenilen başarısız komutlar, oluşturulan yardımcı modüller ve kullanıcı geri bildirimleri `C:\harman\knowledge_base.json` içerisinde tutulur.
- Her otomatik iyileştirmede ilgili dosya `C:\harman\backups\<dosya_adı>_<timestamp>.bak` ile yedeklenir ve `assistant/config/version.json` içindeki sürüm numarasının minör hanesi artırılır.
- İyileştirme döngüsü tamamlandığında `C:\harman\logs\self_update_log.txt` dosyasına zaman damgalı kayıt düşülür; art arda iki hata oluşursa motor otomatik olarak durur.

## Özelleştirilebilir Modül Sistemi

Asistanın kendini geliştirebilmesi için `assistant/core/main.py` içinde tanımlanan
çekirdek artık modül dizinini otomatik keşfediyor ve `assistant/core/updater.py`
aracılığıyla güvenli güncellemeleri destekliyor. Mimari üç ana bileşenden oluşur:

1. **Çekirdek (`assistant/core/main.py`)** – Ayarları yükler, modül dizinini
   keşfeder ve komut çalıştırma isteğini ilgili modüle yönlendirir.
2. **Güncelleme Yöneticisi (`assistant/core/updater.py`)** – Harici JSON
   manifestlerini okuyup yeni modülleri indirir, AST tabanlı güvenlik kontrolü
   uygular ve gerekirse sand-box içinde derleyerek sisteme ekler.
3. **Modül Üreticisi (`assistant/generate_module.py`)** – "Sesli komutla yeni
   modül oluştur" benzeri taleplerde OpenRouter Maverick modelini kullanarak Python kodu
   üretir, tehlikeli import ve fonksiyon çağrılarını filtreler ve sonucu
   `assistant/modules/` dizinine kaydeder.

Varsayılan modüller `assistant/modules/` dizininde bulunur ve örnek olarak
`screen_brightness.py` ekran parlaklığını ayarlamak için
`screen_brightness_control` kütüphanesini kullanır. Yeni modüller oluşturulduğu
veya güncellendiği anda `AssistantCore` bu dosyaları yeniden içe aktarır; böylece
sesli komut akışı ek bir yeniden başlatma olmadan genişler.

## Kurulum

> Aşağıdaki komutları bulunduğunuz ortama göre çalıştırın. Windows'ta `source` komutu bulunmadığından, sanal ortamı etkinleştirmek için PowerShell veya Komut İstemi'ne özgü sözdizimini kullanmanız gerekir.

#### Windows (PowerShell)

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass  # yalnızca gerekli ise
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

#### Windows (Komut İstemi)

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

> **Kolay yol:** Aynı adımları otomatikleştirmek için `windows_setup.bat` dosyasını çalıştırabilirsiniz. Betik Python'u kontrol eder,
> sanal ortamı oluşturur/etkinleştirir, `requirements.txt`'i kurar ve ardından sesli asistan veya CustomTkinter masaüstü arayüzü
> modlarından birini seçmenizi ister.

#### macOS / Linux (Bash)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Tüm çekirdek ve isteğe bağlı modüller için gereken üçüncü parti kütüphaneler `requirements.txt` dosyasında listelenmiştir. `faster-whisper`, `sounddevice` ve `pytesseract` gibi paketlerin harici bağımlılıkları (mikrofon sürücüleri, Tesseract OCR kurulumları vb.) gerekebilir; Windows ortamınız için ilgili yükleyicileri ayrıca kurduğunuzdan emin olun. Tesseract sağlayamayan sistemlerde Harman otomatik olarak `easyocr` tabanlı OCR motoruna geçerek ekran okuma komutlarını çalıştırmaya devam eder.

**Faster-Whisper notu:** Ses tanıma `modules/speech_to_text.py` üzerinden varsayılan olarak Faster-Whisper'ın `small-int8` modelini kullanır. Uygun bir CUDA kurulumu algılanırsa model GPU üzerinde `int8_float16` kipinde çalıştırılır, aksi halde otomatik olarak CPU üzerinde `int8` kipine düşer. Farklı bir modeli veya hesaplama tipini denemek isterseniz `WHISPER_MODEL_ID` ve `WHISPER_COMPUTE_TYPE` ortam değişkenlerini (örneğin `base`, `small`, `float32` vb.) ayarlayabilirsiniz.

### FFmpeg araçları ve `ffmpeg-python`

Harman AI medya dönüştürme görevleri için `ffmpeg-python` paketini kullanır. Paket, sisteminizde çalışan `ffmpeg.exe` ve `ffprobe.exe` ikililerinin hazır olmasını beklediğinden, `windows_setup.bat` aşağıdaki adımları otomatikleştirir:

1. `C:\ffmpeg` dizininde çalışır durumdaki bir FFmpeg dağıtımı arar; yoksa **BtbN FFmpeg Builds** deposundaki `ffmpeg-master-latest-win64-gpl-shared.zip` arşivini indirip `bin`, `include` ve `lib` klasörlerini yerleştirir.
2. Aktif oturum için `PATH` ortam değişkenini `C:\ffmpeg\bin` klasörüne yönlendirir, böylece `ffmpeg` ve `ffprobe` komutları kullanılabilir hale gelir.
3. Python tarafında `ffmpeg-python` paketinin kurulup kurulmadığını `python -c "import ffmpeg"` denetimiyle doğrular.

Bu akış sayesinde PyAV derleme adımlarına gerek kalmadan FFmpeg yetenekleri kullanıma hazır olur. Farklı bir FFmpeg kaynağı tercih etmek isterseniz `scripts\windows\setup_ffmpeg.py` betiğindeki URL'yi özelleştirebilirsiniz.

## Kullanım

### Sesli asistan

```bash
python -m assistant.voice
```

## PowerShell derleme komutları

Yeni katmanlı mimariyi çalıştırmak için önerilen PowerShell komutları:

```powershell
# Python orchestrator (FastAPI + voice core)
python -m harman_ai.core.orchestrator

# FastAPI sunucusunu doğrudan başlatmak için
uvicorn harman_ai.core.api:api --reload

# WPF arayüzünü derlemek için
dotnet build harman_ai/ui/HarmanAISupreme/HarmanAISupreme.csproj

# C++ ajanını CMake ile derlemek için
cmake -S harman_ai/agent -B build/agent
cmake --build build/agent --config Release
```

Sesli oturum başladığında Harman lisans anahtarınızı sorar veya 30 günlük deneme sürümünü etkinleştirmenize izin verir. Ardından "Harman" varsayılan uyandırma kelimesiyle sizi dinlemeye hazır hale gelir (farklı bir hitap tercih ediyorsanız bunu sesli olarak belirtebilirsiniz).

Örnek sesli komutlar:

- "Harman not defterini aç"
- "Harman Epic Games'i kapat"
- "Harman masaüstüne yeni bir Excel oluştur"
- "Harman bu klasörü Geri Dönüşüm Kutusu'na taşı"
- "Harman Google'da yapay zeka haberlerini ara"
- "Harman YouTube'da Lo-fi müzik videolarını bul"
- "Harman sesi yüzde yirmiye düşür"
- "Harman bilgisayarı 15 dakika sonra yeniden başlat"
- "Harman ekranımdaki İngilizce metni Türkçe'ye çevir"
- "Harman bu ekrandaki satın al butonuna tıkla"
- "Harman Spotify'da sonraki şarkıya geç"
- "Harman logo tasarlayıp kaydeder misin?"
- "Harman kendini güncelle ve fare kontrolünü geliştir"

`medya` komutu aşağıdaki eylemleri kabul eder: `oynat`, `durdur`, `duraklat`, `sonraki`, `onceki`, `sesi_artir`, `sesi_azalt`, `sessiz`.

Dosya veya klasör oluştururken "Masaüstü", "Belgeler", `%USERPROFILE%` gibi doğal ifadeler gerçek kullanıcı profiliniz altında çözümlenir; örneğin "Harman masaüstüne notlar adlı bir klasör aç" dediğinizde dosya gerçek masaüstünüze kaydedilir.

Spotify komutlarının etkin olması için masaüstü uygulamasının açık olması, kısayolların devre dışı bırakılmamış olması ve `pyautogui` ile `pywinauto` kütüphanelerinin yüklü bulunması gerekir.

Komutlar `assistant/core/assistant.py` dosyasındaki kayıtlı işlevlerden gelir. Yeni bir yetenek eklemek için `Command` nesnesi oluşturup `JarvisAssistant.register` ile kaydedebilir ve sesli planlayıcıya yeni davranışlar tanıtabilirsiniz.

### Grafik arayüz (CustomTkinter)

Koyu temalı, mavi-mor neon vurgulu masaüstü paneli Harman AI'nin tüm modüllerini sekmeli bir yapı üzerinden yönetmenizi sağlar. Her sekme farklı bir yeteneği kontrol eder (Dashboard, Features, Premium, System, Design Studio, Learning, Settings, Web Tools).

```bash
python -m assistant.ui.desktop_app
```

### Windows exe olarak paketleme

Tek dosya `.exe` paketleri üretmek için `packaging\build_exe.bat` betiğini kullanın. Betik, sanal ortamı etkinleştirip PyInstaller
mevcut değilse kurar ve sesli asistan (`HarmanVoice.exe`) ile masaüstü arayüzü (`HarmanDesktop.exe`) için ayrı veya ikisini birden
paketleme seçenekleri sunar.

```bat
cd packaging
build_exe.bat
```

Başarılı derlemenin ardından çıktılar `dist\` klasörüne yerleştirilir. İsteğe bağlı olarak PyInstaller çıktısını ayrı bir kurulum
betiği veya MSI paketine dönüştürebilirsiniz.

Çalışma sırasında yapılan değişiklikler otomatik olarak `C:/harman/config.json` dosyasına yazılır. Windows dışında çalıştırıldığında aynı yapı depo kökündeki `harman_data/config.json` altına kaydedilir. Panel kapandıktan sonra da bu ayarlar sesli modla paylaşılır.

Arayüz; sistem kaynak göstergeleri, premium lisans yönetimi, PowerShell konsolu, logo tasarım önizlemesi, öğrenme raporları, tema/seçenek ayarları ve son web aramalarını tek ekranda toplar.

### Lisans doğrulaması ve deneme sürümü

İlk kez sesli modu çalıştırdığınızda Harman sizden bir lisans anahtarı ister. Geçerli bir anahtar girildiğinde arka uçtaki FastAPI servisine (`license.server_url`) istek gönderilir, doğrulama başarılı olursa ayrıntılar `C:/harman/license.json` dosyasına kaydedilir ve tekrar sorulmaz.

Anahtarınız yoksa Enter tuşuna basarak **30 günlük deneme sürümü** başlatabilirsiniz. Deneme süresi dolduğunda aynı istem yeniden görüntülenir; bu noktada yeni bir lisans girmeniz veya sunucu yöneticinizle iletişime geçmeniz gerekir. Dilerseniz `HARMAN_LICENSE_KEY` ve `HARMAN_LICENSE_URL` ortam değişkenlerini tanımlayarak istemi otomatik geçebilirsiniz.

Lisans sunucusunu yerelde başlatıyorsanız depo kökündeki `server/scripts/install_database.py` betiği ilk kurulum sırasında gerekli tabloları oluşturur. Varsayılan olarak `server/database/license.db` altında SQLite veritabanı hazırlanır:

```bash
python -m server.scripts.install_database
```

PostgreSQL gibi farklı bir veritabanı kullanacaksanız `.env` dosyasında `DATABASE_URL` tanımlayabilir veya `--database-url` parametresiyle bağlantı adresini geçebilirsiniz. Aynı betik `server/sql/license_schema.sql` dosyasındaki komutları uygulayarak tablo şemasını içeri aktarır.

### Sesli asistan modu

1. İlk çalıştırmada Coqui `TTS` kütüphanesi XTTS v2 modelini indireceği için internet bağlantısı gerektiğini unutmayın. GPU mevcutsa otomatik olarak CUDA kullanılır, aksi halde CPU üzerinde çalışır.

2. `OPENROUTER_API_KEY` ortam değişkeninizi tanımlayın (betik varsayılan bir anahtar yazsa da kendi OpenRouter anahtarınızı kullanmanız önerilir):

   ```powershell
   setx OPENROUTER_API_KEY "sk-or-v1-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
   ```

   > PowerShell yerine Komut İstemi kullanıyorsanız `set OPENROUTER_API_KEY=...` sözdizimini tercih edin. macOS/Linux tarafında `export OPENROUTER_API_KEY=...` şeklinde ayarlayabilirsiniz.
> Spotify masaüstü kontrolü API gerektirmez; uygulamanın açık olması ve kısayolların çalışması yeterlidir.

4. Mikrofon ve hoparlörünüzün erişilebilir olduğundan emin olun.

5. Sesli asistanı başlatın:

   ```bash
   python -m assistant.voice
   ```

   Alternatif olarak `windows_setup.bat` betiğinden **[2] Sesli asistan (VOICE)** seçeneğini kullanabilirsiniz.

Asistan açıldığında XTTS v2 motoru üzerinden sizi doğal bir Türkçe sesle karşılar. Varsayılan ton "Tanja Adelina"dır; "sesi değiştir", "kadın sesi yap" gibi ifadelerle `ses_ton` komutunu tetikleyerek listedeki 50+ sesteki tonlardan birini seçebilirsiniz. Harman "Hangi ses tonunu kullanmamı istersin?" diyerek seçenekleri sunar ve seçiminizi kalıcı hafızaya kaydeder. Ayrıca "Artık sana Berkan diye seslenmek istiyorum" gibi bir cümle kurduğunuzda bu tercih de hatırlanır ve bir sonraki oturumda geçerli olur. Harman konuşmanız bitene kadar bekler, cevabını verdikten sonra kısa süre daha aktif kalarak ek sorularınızı siz yeniden seslenmeden dinler. OpenRouter planlayıcısı gerektiğinde birden fazla komutu sırayla üretip çalıştırır; Harman istediğiniz web sayfalarını açar, YouTube videolarını başlatır, dosya/klasör oluşturur, Spotify'ı yönetir, medya ve sistem sesini ayarlar, zamanlanmış yeniden başlatmalar oluşturur, PowerShell komutları çalıştırır, HTML bakım sayfası hazırlayabilir veya açıklamasını verdiğiniz logoları Maverick modeliyle tasarlayıp `C:\harman\designs` klasörüne kaydedebilir. Komut üretilemediğinde duygunuza göre neşeli, esprili, kararlı ya da empatik bir üslupla sohbet ederek yanıt verir.

Harman bir komutu yerine getiremediğinde (örneğin "Epic Games" uygulamasını bulamamak veya "15 saniye sonra yeniden başlat" talimatını tanımlayamamak gibi) önce Windows'taki Start Menu kısayollarını ve yaygın program dizinlerini tarayarak yeni yollar keşfetmeye çalışır, ardından OpenRouter planlayıcısını "öğrenme" modunda çağırarak mevcut komutlardan veya `powershell` aracından yeni bir çözüm çıkarır. Başarılı olduğunda komut dizisini kalıcı hafıza dosyasına kaydeder: Windows'ta varsayılan olarak `C:\harman\knowledge.json`, diğer ortamlarda depo kökündeki `harman_data/knowledge.json`. Aynı komutu tekrar verdiğinizde önce bu bilgiye başvurarak zamanı boşa harcamaz. Uyandırma kelimeleri de aynı dosyada saklanır, böylece sonraki oturumlarda "Berkan" gibi yeni çağrılar geçerli kalır. "Harman çıkış" (veya seçtiğiniz yeni uyandırma kelimesiyle "çıkış") dediğinizde oturum sonlanır.

Konuşmalarınız da aynı hafızaya kaydedildiği için "daha önce ne konuşmuştuk" gibi sorulara Harman son diyalogların özetini vererek yanıt verebilir. Ekranda açık olan içerikleri anlaması gerekiyorsa `ekran_oku` ile OCR sonuçlarını okuyabilir, `ekran_cevir` komutuyla görüntüdeki metni Türkçe'ye çevirebilir, `ekran_son` ile de en son analiz ettiği içeriği tekrar hatırlatabilir. İhtiyaç halinde `ekran_tikla` komutuyla belirttiğiniz metni (veya dosya yolunu verdiğiniz bir görseli) bulur ve otomatik olarak üzerine tıklar. Bu komutlar Google'ın çeviri servisinden yararlandığı için aktif bir internet bağlantısı gerektirir.

Kendi kendine gelişim için `self_guncelle` komutunu kullanarak küçük Python parçacıkları kaydedebilirsiniz. Harman bu parçacıkları kalıcı hafıza dizinindeki `self-updates` klasörüne yazar (`C:\harman\self-updates` veya `harman_data/self-updates`), komutu aldığında çalıştırır ve her yeni oturum açılışında tekrar uygular. Kodunuz içinde `def apply(assistant): ...` fonksiyonu tanımlarsanız Harman bu fonksiyonu çağırarak yeni komutlar kaydedebilir veya mevcut davranışlarını güncelleyebilir.

Bir görev gerçekten başarısız olursa Harman size "tekrar denememi ister misin?" diye sorar; onayınızla birlikte yeni yollar araştırır, başarılı olursa sonucu kaydeder ve bir dahaki sefere aynı görevi beklemeden gerçekleştirir.

> **Sesli çıktı notu:** Harman Coqui XTTS v2 modelini (`TTS` + `numpy` + `sounddevice`) kullanarak konuşma üretir. Sağlıklı barge-in davranışı için `PyAudio`, `sounddevice` ve `webrtcvad` kütüphanelerinin kurulu, mikrofon/hoparlör aygıtlarınızın da Windows tarafından görülebilir olması gerekir.

> **Durum kartı:** Sesli mod etkinleştiğinde `assistant/ui/status_popup.py` ekranın sağ üstünde küçük bir pencere açarak Harman'ın o anki durumunu ("Harman sizi dinliyor", "Düşünüyor…", "Araştırıyor…", "İşlem uygulanıyor…", "Cevabınızı bekliyorum…" vb.) gösterir. Tkinter çalışma zamanı devre dışıysa pop-up otomatik olarak kapatılır ve sesli deneyim devam eder.

## Mimari Özeti

- `assistant/core`: Komut altyapısı, bağlam yönetimi ve ana asistan sınıfı.
- `assistant/automation`: Dosya sistemi, uygulama kontrolü, Excel ve sistem düzeyi yardımcılar.
- `assistant/speech`: Ses tanıma ve ses sentezi için sarmalayıcılar.
- `audio/`: Barge-in destekli TTS oynatımı ve mikrofon VAD monitörü yardımcıları.
- `assistant/ai`: OpenRouter tabanlı planlayıcı bileşenleri.
- `assistant/plugins`: PDF ve OCR gibi isteğe bağlı modüller.
- `assistant/voice.py`: Sesle tetiklenen deneyim için giriş noktası.

Daha kapsamlı mimari için `docs/architecture.md` dosyasına bakabilirsiniz.

## Güvenlik ve Sorumluluk Reddi

- Dosya ve süreç işlemleri geri döndürülemez olabilir; üretim ortamlarında ek güvenlik kontrolleri uygulayın.
- Sesli komutlar için kimlik doğrulama/rol temelli erişim eklenmelidir.
- Spotify masaüstü kontrolü fiziksel cihazda gerçekleştiğinden, otomatik kısayolları denemeden önce uygulamanın ön planda olduğundan emin olun.

## Katkı

Yeni komutlar veya entegrasyonlar eklerken her modül için kapsamlı dokümantasyon ve gerekli bağımlılıkları README'ye eklemeyi unutmayın.


## Bulut Hafıza ve Lisans Sunucusu

Yeni FastAPI tabanlı arka uç, birden fazla cihaz arasında paylaşılan bilgileri merkezi bir veritabanında saklar ve lisans kontrolünü
başlangıçta zorunlu kılar. Sunucu bileşenleri `server/` klasöründe yer alır ve aşağıdaki alt bölümlere ayrılmıştır:

- `app/main.py` – FastAPI uygulaması, v1 API yönlendiricileri ve CORS yapılandırması
- `app/models/` – SQLAlchemy modelleri (kullanıcı, lisans, cihaz, hafıza öğesi, olay, organizasyon)
- `app/schemas/` – Pydantic istek/yanıt modelleri
- `app/services/` – Lisans doğrulama, hafıza sorgulama/ekleme ve olay günlüğü iş mantığı
- `app/api/v1/` – Lisans doğrulama, hafıza yönetimi, etkinlik kaydı ve yönetici kimlik doğrulaması için REST uç noktaları
- `alembic/` – Veritabanı şemasını yönetmek için göç (migration) betikleri

### Sunucuyu Çalıştırma

1. `.env.example` dosyasını kopyalayın ve gerekli değerleri girin:
   ```bash
   cd server
   cp .env.example .env
   ```

2. Geliştirme için SQLite varsayılanını kullanabilir veya `DATABASE_URL` değerini PostgreSQL bağlantı dizesi ile değiştirebilirsiniz
   (`postgresql+psycopg2://kullanici:sifre@host:5432/harman`).

3. Alembic ile veritabanını hazırlayın:
   ```bash
   alembic upgrade head
   ```

4. Uygulamayı başlatın:
    ```bash
    uvicorn app.main:app --reload
    ```

    > **Kolay yol:** Depo kökündeki `server_start.bat` betiği sanal ortamı etkinleştirip SQLite şemasını hazırladıktan sonra varsayılan olarak `uvicorn server.app.main:app --reload` komutunu çalıştırır. Üretim benzeri bir süreç için `server_start.bat --prod` kullanarak `0.0.0.0` üzerinde birden fazla worker ile başlatabilirsiniz.

  Varsayılan olarak servis `http://127.0.0.1:8000` adresinde çalışır ve OpenAPI dokümantasyonu `http://127.0.0.1:8000/docs` altında
  mevcuttur.

### Lisans Akışı

- `POST /v1/license/verify`: İstemciden gelen lisans anahtarını ve donanım kimliğini doğrular; limitler uygunsa cihazı kaydeder ve
  JWT döndürür.
- `GET /v1/license/status`: Lisans durumunu ve kayıtlı cihazları listeler.
- `DELETE /v1/license/device/{hwid}`: Belirtilen cihazı lisans havuzundan siler.

### Hafıza API'si

- `GET /v1/memory/query`: GLOBAL veya USER kapsamındaki kayıtları döndürür; etiket ve anahtar filtreleri destekler.
- `POST /v1/memory/upsert`: Kullanıcı veya ajan kaynaklı yeni bilgiler ekler/günceller. Yazma kuralları kapsam ve görünürlük
  denetimleriyle korunur.
- `DELETE /v1/memory/item/{id}`: Yetkiye bağlı olarak hafıza girdilerini kaldırır.

Tüm yazma işlemleri olay günlüğüne (`events` tablosu) kaydedilir ve oran sınırlayıcı (rate limiter) ile korunur.

### İstemci Entegrasyonu

Masaüstü istemcisi için iki yeni yardımcı sınıf sağlanır:

- `client/assistant/licensing/license_client.py` – Lisans doğrulama, cihaz yönetimi ve JWT elde etme.
- `client/assistant/memory/remote_memory.py` – Yetkili çağrılarla bulut hafızasına sorgu/ekleme işlemleri.

Örnek bir başlangıç akışı `client/examples/test_flow.py` dosyasında yer alır. Lisans doğrulandıktan sonra alınan JWT `MemoryClient`
örneğine verilerek GLOBAL ve USER kapsamındaki kayıtlar eşitlenir. Sunucuya erişilemediği durumlarda masaüstü istemcisi yerel
önbelleğe yazıp bağlantı tekrar sağlandığında kuyruğu boşaltacak şekilde genişletilebilir.

### Senkronizasyon ve Önbellek

Sunucu yanıtları, istemcinin `C:\\harman\\cache\\memory_cache.json` (veya diğer işletim sistemlerinde `harman_data/cache/memory_cache.json`)
dosyasına saklanacak şekilde tasarlanmıştır. Bu depoda henüz kuyruklama kodu yer almıyor; ancak API yanıtları JSON olarak döndüğü
için yerel hafızaya eklenmeleri kolaydır. Yazma çatışmalarında en son güncelleme (`updated_at`) kazanan olarak kabul edilir.

### Lisans Anahtarı Oluşturma (Geliştirici Notu)

Sunucu tarafında yönetici hesabı oluşturup yeni lisans anahtarları üretmek için `licenses` tablosuna kayıt ekleyebilirsiniz. Bir
lisansın `max_devices` değeri, aynı anahtarın kaç farklı HWID ile eşleşebileceğini belirler. `trial` statüsü kısa süreli deneme
senaryolarına olanak tanır.

### Geliştirici Portalı

FastAPI uygulaması artık yalnızca geliştiricilerin erişebildiği şifre korumalı bir web arayüzü içerir. Portal, lisans durumlarını güncelleme, kullanıcıların kendini geliştirme (`self update`) izinlerini yönetme ve bulut hafızasındaki kayıtları inceleme/temizleme gibi görevleri görselleştirir.

1. Yönetici (admin) kullanıcı olarak giriş yapın: `http://<sunucu-adresi>:8000/admin/login`
2. Başarılı kimlik doğrulamasında JWT çerezi tarayıcıya saklanır ve yönetim paneli açılır.
3. Portal, son olay günlüklerini, lisans tablolarını ve kullanıcıların self update durumlarını gerçek zamanlı olarak gösterir; formlar üzerinden yapılan değişiklikler API'ye otomatik olarak işlenir.

Portal statik varlıkları `/admin/static` altında sunulur ve API şeması dışında tutulur; böylece son kullanıcılar bu arayüze erişemez.

## İstemciyi Lisans Sunucusuna Bağlama

Aşağıdaki örnek, masaüstü asistanını başlatmadan önce lisans ve hafıza servisine bağlanmayı gösterir:

```python
from client.assistant.licensing.license_client import LicenseClient
from client.assistant.memory.remote_memory import MemoryClient

license_client = LicenseClient(base_url="http://localhost:8000", license_key="YOUR-LICENSE-KEY")
verification = license_client.verify()

memory_client = MemoryClient(base_url="http://localhost:8000", jwt_provider=lambda: license_client.jwt or "")
user_prefs = memory_client.query(scope="USER", tags=["prefs"])
```

Bu veriler, Harman'ın yerel hafızasıyla birleştirilerek uyandırma kelimesi, konuşma tonu veya özel otomasyon şablonlarının cihazlar
arasında paylaşılmasını sağlar.
