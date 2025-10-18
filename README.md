# Harman AI Masaüstü Asistanı

Jarvis benzeri, Windows işletim sisteminin tamamını sesli veya metin tabanlı komutlarla yönetebilmeyi hedefleyen modüler bir yapay zeka asistanı için Python temelli bir prototip.

> **Not:** Depoda bulunan kod bileşenleri mimariyi ve entegrasyon noktalarını sunar. Gerçek Windows otomasyonu ve sesli etkileşim için belirtilen üçüncü parti kütüphanelerin kurulması ve gerekli API anahtarlarının tanımlanması gerekir.

## Özellikler

- 🎯 **Komut Yöneticisi** – `JarvisAssistant` sınıfı, eklenebilir komutlar ile metin tabanlı etkileşim sağlar.
- 🗂️ **Dosya Yönetimi** – Dosya arama, geri dönüşüm kutusuna taşıma veya kalıcı silme fonksiyonları (`assistant.automation.files`).
- 🪟 **Uygulama Kontrolü** – Windows üzerinde uygulama açma/kapatma (`assistant.automation.apps`).
- 📊 **Excel Otomasyonu** – `openpyxl` tabanlı hücre ve tablo yazma yardımcıları (`assistant.automation.excel`).
- 🔊 **Sesli Etkileşim Arayüzleri** – `pyttsx3` ve `speech_recognition` için sarmalayıcılar (`assistant.speech.speech`).
- 🎵 **Spotify**, 🖼️ **OCR**, 📄 **PDF** gibi isteğe bağlı eklentiler (`assistant.plugins`).
- 💡 **CLI Deneyimi** – Terminal üzerinden tek komut veya etkileşimli kullanım (`python -m assistant.cli`).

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

#### macOS / Linux (Bash)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Tüm çekirdek ve isteğe bağlı modüller için gereken üçüncü parti kütüphaneler `requirements.txt` dosyasında listelenmiştir. `SpeechRecognition` veya `pytesseract` gibi paketlerin harici bağımlılıkları (mikrofon sürücüleri, Tesseract OCR kurulumları vb.) gerekebilir; Windows ortamınız için ilgili yükleyicileri ayrıca kurduğunuzdan emin olun.

## Kullanım

### Tek seferlik komut

```bash
python -m assistant.cli yardim
```

### Etkileşimli mod

```bash
python -m assistant.cli --interactive
```

Örnek komutlar:

- `yardim`
- `baglam`
- `uygulama_ac "notepad.exe"`
- `uygulama_kapat notepad.exe`
- `dosya_ara rapor C:\\Users\\Public`
- `dosya_sil C:\\Users\\Public\\rapor.xlsx`
- `excel_yaz calisma.xlsx Sheet1 A1 "Merhaba Dünya"`

Komutlar `assistant/core/assistant.py` dosyasındaki kayıtlı işlevlerden gelir. Yeni bir yetenek eklemek için `Command` nesnesi oluşturup `JarvisAssistant.register` ile kaydedebilirsiniz.

## Mimari Özeti

- `assistant/core`: Komut altyapısı, bağlam yönetimi ve ana asistan sınıfı.
- `assistant/automation`: Dosya sistemi, uygulama kontrolü, Excel ve sistem düzeyi yardımcılar.
- `assistant/speech`: Ses tanıma ve ses sentezi için sarmalayıcılar.
- `assistant/plugins`: Spotify, PDF ve OCR gibi isteğe bağlı modüller.
- `assistant/cli.py`: Terminal tabanlı deneyim.

Daha kapsamlı mimari için `docs/architecture.md` dosyasına bakabilirsiniz.

## Güvenlik ve Sorumluluk Reddi

- Dosya ve süreç işlemleri geri döndürülemez olabilir; üretim ortamlarında ek güvenlik kontrolleri uygulayın.
- Sesli komutlar için kimlik doğrulama/rol temelli erişim eklenmelidir.
- Spotify ve benzeri servisler için kişisel API anahtarlarının gizli tutulması gerekir.

## Katkı

Yeni komutlar veya entegrasyonlar eklerken her modül için kapsamlı dokümantasyon ve gerekli bağımlılıkları README'ye eklemeyi unutmayın.

