# Harman AI Mimarisi

Bu belge, Windows üzerinde tam kontrol sağlamayı hedefleyen Harman AI masaüstü asistanının modüler mimarisini özetler.

## Genel Bakış

```
assistant/
├── audio/
│   ├── mic_vad_monitor.py # webrtcvad + sounddevice tabanlı barge-in dinleme
│   └── tts_player.py      # Durdurulabilir TTS oynatıcı (XTTS + yedek akış)
├── core/
│   ├── assistant.py      # Komut kayıt ve yürütme altyapısı
│   ├── command.py        # Komut soyutlaması ve bağlam nesneleri
│   ├── context.py        # Yetenek bayrakları ve kullanıcı bilgileri
│   ├── main.py           # Çekirdek bootstrap ve modül yükleme
│   └── updater.py        # Güvenli modül indirme ve yeniden yükleme
├── ai/
│   └── maverick.py       # OpenRouter Llama 4 Maverick tabanlı planlayıcı
├── automation/
│   ├── apps.py           # Windows uygulamalarını açma / kapatma
│   ├── files.py          # Dosya arama, masaüstü/belgeler kısayollarını çözme ve şablon yardımcıları
│   ├── excel.py          # openpyxl tabanlı Excel otomasyonu
│   ├── system.py         # Pano, ekran görüntüsü, medya, ses, yeniden başlatma ve PowerShell kontrolü
│   ├── media.py          # ffmpeg-python ile ses çıkarma ve medya analiz yardımcıları
│   ├── design.py         # OpenRouter yönlendirmeli logo tasarımları üretir ve kalıcı klasöre kaydeder
│   ├── spotify.py        # Spotify masaüstünü yerel kısayollarla kontrol eder
│   ├── vision.py         # OCR temelli ekran okuma ve çeviri yardımcıları
│   └── web.py            # Tarayıcı açma, arama ve medya komutları
├── learning/
│   ├── conversation.py   # Konuşmaları ve kullanıcı tercihlerinin hafızası
│   ├── knowledge.py      # Kalıcı bilgi deposu ve öğrenme yöneticisi
│   └── self_update.py    # Kendini geliştirme parçacıklarını saklayan çalışma alanı
├── modules/
│   ├── system_control.py # Win32 API ile oturum kontrolü ve yeniden başlatma zamanlayıcısı
│   ├── file_search.py    # Dosya arama / klasör oluşturma yardımcıları
│   ├── screen_brightness.py # Ekran parlaklığı uzantısının dış yüzeyi
│   └── ai_extensions/
│       └── screen_brightness.py # `screen_brightness_control` ile gerçek parlaklık denetimi
├── speech/
│   └── speech.py         # Coqui XTTS v2, URL filtreleme ve speech_recognition sarmalayıcıları
├── ui/
│   ├── desktop_app.py    # CustomTkinter sekmeli masaüstü arayüz
│   ├── tabs/             # Dashboard, Features, Premium, System, Design, Learning, Settings, Web Tools sekmeleri
│   └── status_popup.py   # Sesli oturumlar için durum kartı
├── plugins/
│   ├── pdf.py            # PyPDF2 ile PDF okuma
│   └── ocr.py            # pytesseract tabanlı OCR
├── voice.py              # Wake-word tabanlı sesli arayüz + barge-in kontrolü
```

## Akış

1. **Ses Girişi** – `SpeechRecognizer` mikrofon verisini işler ve komut üretir.
2. **Komut Ayrıştırma** – Metin `JarvisAssistant.handle_text` tarafından ayrıştırılır; birden fazla adım varsa satır satır çalıştırılır.
3. **Komut Kayıtları** – `CommandRegistry`, komutu doğru işleve yönlendirir.
4. **İcra** – İlgili modül (ör. `automation.apps`) gerçek işlemi gerçekleştirir.
5. **Yanıt** – `AssistantResponse` nesnesi kullanıcıya dönecek mesajı ve başarı bilgisini (`success`) içerir.

## Yetenek Yönetimi

`AssistantContext` sınıfı, hangi modüllerin etkin olduğunu belirleyen bayraklar içerir. Üretim ortamında:

- Donanım desteklenmiyorsa (örn. mikrofon yoksa) ilgili bayraklar kapatılabilir.
- Her komut, kritik işlemlerden önce `context.is_enabled(...)` kontrolü yapacak şekilde genişletilebilir.

## Güvenlik Katmanları

- **İzin Yönetimi:** Komutlar çalıştırılmadan önce kullanıcı rolü/kimliği doğrulanmalıdır.
- **İşlem Günlüğü:** Tüm kritik işlemler kalıcı bir log dosyasına yazılmalıdır.
- **Geri Alma:** Dosya silme gibi işlemler için `send2trash` kullanılarak güvenli silme varsayılan hale getirilmiştir.

## Genişletme Rehberi

1. `Command` nesnesi oluşturun.
2. Gerekirse yeni bir modül ekleyin (örn. `assistant/automation/outlook.py`).
3. `JarvisAssistant._bootstrap_default_commands` içerisine veya ayrı bir bootstrap fonksiyonuna kaydedin.
4. Sesli deneyimde yeni komutu belgelendirin.

## Modül Güncelleyici ve Otomatik Üretim

- `AssistantCore` (bkz. `assistant/core/main.py`), başlangıçta `assistant/modules/`
  dizinindeki `.py` dosyalarını ve alt paketleri keşfeder.
- `ModuleUpdater` (bkz. `assistant/core/updater.py`), `config/settings.json`
  içinde belirtilen manifest URL'sini okuyarak yeni sürümleri indirir,
  `validate_module_source` ile tehlikeli import/çağrı denetimi yapar ve gerekirse
  ayrı bir alt süreçte `py_compile` çalıştırarak güvenlik kontrolünden geçirir.
- `ModuleGenerator` (bkz. `assistant/generate_module.py`), “sesli komutla modül
  oluştur” senaryoları için OpenRouter Maverick modelinden Python kodu ister, AST tabanlı
  kontrollerden geçirir ve sonuç dosyasını `assistant/modules/` dizinine kaydeder.
- Örnek olarak `assistant/modules/screen_brightness.py`, oluşturulan kodu
  modüler bir yapıda sunar ve gerçek parlaklık ayarı `ai_extensions` alt
  paketinde tutulur.

## Masaüstü Arayüzü

`assistant/ui/desktop_app.py`, CustomTkinter kullanarak sekmeli bir kontrol paneli sunar. UIConfigManager (`assistant/ui/config_manager.py`), ayarları Windows'ta `C:/harman/config.json` dosyasında, diğer ortamlarda `harman_data/config.json` altında saklar.

Sekmeler:
- **Dashboard** – Sistem kaynak grafikleri, son komutlar, mikrofon/hoparlör durumu ve dinleme/öğrenme anahtarları.
- **Features** – Dosya yönetimi, uygulama kontrolü, web otomasyonu gibi modülleri tek tıklamayla etkin/pasif yapar.
- **Premium** – Auto-self improvement, adaptif kişilik, lisans anahtarı girişi ve neural log görüntüleme.
- **System Controls** – Ses/parlaklık sürgüleri, yeniden başlatma zamanlayıcısı, disk temizleme ve PowerShell konsolu.
- **Design Studio** – OpenRouter destekli logo üretimi, önizleme ve `C:/harman/designs` klasörüne kaydetme.
- **Learning & Memory** – Konuşma geçmişi, öğrenilen komut sayısı, `self_update_log.txt` ve `self_diagnostics_report.txt` içeriği.
- **Settings** – Tema, renk paleti, ses tonu ve OpenRouter API anahtarı.
- **Web Tools** – Google/YouTube araması, resmi site ve tarayıcı kısayolları ile son 10 arama geçmişi.

## Sesli Asistan Entegrasyonu

- `SpeechRecognizer.listen` metodu Google Speech API'yi kullanır; ortam gürültüsüne uyum sağlamak için dinamik eşik ayarı, daha uzun bekleme süresi ve alternatif sonuç kontrolü ile Türkçe kelimelerin kaçırılması azaltılır.
- `SpeechSynthesizer.speak`, URL'leri temizleyip Coqui XTTS v2 modelinden alınan PCM verisini `sounddevice`/PyAudio ile doğrudan oynatır.
- `assistant.controller.VoiceAssistantController`, `audio.tts_player` ve `audio.mic_vad_monitor` ile birlikte barge-in davranışını yönetir; `webrtcvad` yalnızca gerçek konuşmayı algıladığında TTS'i durdurur ve tekrar dinlemeyi başlatır.
- Wake-word işleyici, kullanıcı duygusuna göre neşeli/esprili/kararlı yanıtlar oluşturur, tercih ettiğiniz yeni uyandırma kelimelerini kalıcı olarak saklar ve kısa süreli sohbet modunda yeniden seslenmenizi beklemeden sizi dinlemeye devam eder. Başarısızlık halinde izin ister, kabul edilirse OpenRouter ile yeni çözüm araştırır.
- Konuşma hafızası modülü, diyalog özetlerini ve görev sonuçlarını kaydederek “daha önce ne konuştuk” gibi takip sorularını yanıtlamayı sağlar.
- `automation.vision` modülü, ekran görüntülerini OCR ile okur, `googletrans` yardımıyla çeviri üretir ve OCR/şablon eşleşmeleriyle ekrandaki hedeflere tıklamayı destekler.

## Öğrenme Döngüsü

- `KnowledgeStore`, Windows'ta `C:\harman\knowledge.json`, diğer ortamlarda ise depo kökündeki `harman_data/knowledge.json` dosyasında komutlara dair çözümleri, öğrenilmiş makroları ve kullanıcı tercihlerini (ör. özel uyandırma kelimeleri) saklar.
- `LearningManager`, komut çalışmadan önce daha önce bulunan yolları dener; başarısızlık durumunda `automation.apps.find_application_candidates` fonksiyonu ile Start Menu ve Program Files dizinlerini tarar ve OpenRouter planlayıcısını kullanarak yeni komut dizileri veya `powershell` talimatları üretir.
- `SelfUpdateWorkspace`, aynı kalıcı dizindeki `self-updates` klasörünü kullanarak Harman'ın kendi komut kayıtlarını ve davranışlarını dinamik olarak güncellemesine izin verir; `self_guncelle` komutu bu çalışma alanına yeni kod ekler.
- `assistant.logging_utils` modülü, logları hem konsola hem de `assistant/logs/debug.log` dosyasına yönlendirir; `debug_ac` / `debug_kapat` komutlarıyla seviye yönetilir.
- Yeni bir çözüm bulunduğunda, tekrar kullanabilmek için depoya kaydedilir ve kullanıcıya öğrenildiği bildirilir.

## Gelecek Çalışmalar

- 🎯 Doğal dil anlayışı için yerel LLM entegrasyonu.
- 🛡️ Komut yetkilendirme katmanı ve audit logları.
- 🌐 Uzak erişim (ör. WebSocket tabanlı mobil istemci).

## Bulut Sunucusu ve Geliştirici Portalı

- `server/app/main.py`, FastAPI örneğine REST API'yi (`/v1`) ve yalnızca geliştirici/admin hesaplarının erişebileceği `/admin` portalını birlikte ekler.
- `web/router.py`, Jinja2 tabanlı şablonlarla lisans durumlarını, kullanıcı self update izinlerini ve hafıza kayıtlarını yönetebileceğiniz arayüzü sağlar.
- Portal, tarayıcıda oturum için HTTP-only JWT çerezi (`ADMIN_COOKIE_NAME`) kullanır; böylece son kullanıcı uygulamaları erişim sağlayamaz.
- Tüm güncellemeler SQLAlchemy üzerinden gerçekleştirilir ve `events` tablosu aracılığıyla audit loglarına işlenir.

