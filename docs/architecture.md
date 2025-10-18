# Harman AI Mimarisi

Bu belge, Windows üzerinde tam kontrol sağlamayı hedefleyen Harman AI masaüstü asistanının modüler mimarisini özetler.

## Genel Bakış

```
assistant/
├── core/
│   ├── assistant.py      # Komut kayıt ve yürütme altyapısı
│   ├── command.py        # Komut soyutlaması ve bağlam nesneleri
│   └── context.py        # Yetenek bayrakları ve kullanıcı bilgileri
├── ai/
│   └── gemini.py         # Gemini 2.5 Flash tabanlı planlayıcı
├── automation/
│   ├── apps.py           # Windows uygulamalarını açma / kapatma
│   ├── files.py          # Dosya arama, oluşturma ve şablon yardımcıları
│   ├── excel.py          # openpyxl tabanlı Excel otomasyonu
│   ├── system.py         # Pano, ekran görüntüsü, medya ve fare/klavye kontrolü
│   ├── spotify.py        # Spotipy ile Spotify oynatma ve favori yönetimi
│   └── web.py            # Tarayıcı açma, arama ve medya komutları
├── speech/
│   └── speech.py         # pyttsx3 + ElevenLabs ses sentezi ve speech_recognition sarmalayıcıları
├── plugins/
│   ├── spotify.py        # Spotipy ile Spotify kontrolü
│   ├── pdf.py            # PyPDF2 ile PDF okuma
│   └── ocr.py            # pytesseract tabanlı OCR
├── voice.py              # Wake-word tabanlı sesli arayüz
└── cli.py                # Terminal arabirimi
```

## Akış

1. **Ses / Metin Girişi** – `SpeechRecognizer` veya CLI kullanıcıdan komut alır.
2. **Komut Ayrıştırma** – Metin `JarvisAssistant.handle_text` tarafından ayrıştırılır; birden fazla adım varsa satır satır çalıştırılır.
3. **Komut Kayıtları** – `CommandRegistry`, komutu doğru işleve yönlendirir.
4. **İcra** – İlgili modül (ör. `automation.apps`) gerçek işlemi gerçekleştirir.
5. **Yanıt** – `AssistantResponse` nesnesi kullanıcıya dönecek mesajı içerir.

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
4. CLI veya sesli katmanda yeni komutu belgelendirin.

## Sesli Asistan Entegrasyonu

- `SpeechRecognizer.listen` metodu Google Speech API'yi kullanır; çevrimdışı alternatifler için Vosk gibi kütüphaneler entegre edilebilir.
- `SpeechSynthesizer.speak`, çevrimdışı senaryolar için `pyttsx3`, çevrimiçi senaryolar için ise otomatik Türkçe ses seçimiyle ElevenLabs TTS üzerinden çıktı üretir ve duygusal ton uygular.
- Wake-word işleyici, kullanıcı duygusuna göre neşeli/esprili/kararlı yanıtlar oluşturur ve planlayıcıdan gelen talimatları doğal konuşmaya dönüştürür.

## Gelecek Çalışmalar

- 🎯 Doğal dil anlayışı için yerel LLM entegrasyonu.
- 🛡️ Komut yetkilendirme katmanı ve audit logları.
- 🌐 Uzak erişim (ör. WebSocket tabanlı mobil istemci).
- 🧠 Öğrenilebilir makrolar için kayıt/tekrar mekanizması.

