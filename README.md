# Harman AI Supreme İskeleti

## Genel Bakış
Harman AI Supreme, masaüstü otomasyonunu görüş, konuşma, otomasyon, bellek ve öğrenme
alt sistemleriyle bir araya getiren modüler bir asistandır. Bu depo, üretim odaklı
bir başlangıç noktası olarak her modül için çalıştırılabilir örnek kodlar ve klasör
yapısı sunar.

## Depo Yapısı
- `core/` — Orkestrasyon, görev planlama, LLM entegrasyonu ve tekrar kullanılabilir rutinler.
- `vision/` — Ekran yakalama, OCR, arayüz tespiti ve çeviri yardımcıları.
- `automation/` — Girdi kontrolü, makro kaydı ve uygulama adaptörleri.
- `speech/` — Konuşmadan metne, metinden konuşmaya ve ses yönlendirme araçları.
- `video/` — Ekran kaydı, transkripsiyon hizalama, sahne analizi ve Soru-Cevap.
- `memory/` — Vektör depolama, SQLite meta verileri ve RAG arayüzü.
- `learning/` — Deneyim kaydı, araştırma ajanı, sandbox eğitimi ve politika güncellemeleri.
- `security/` — Yetki politikaları, kimlik doğrulama kapısı, sandbox yürütme, denetim kayıtları.
- `system_agent/` — gRPC üzerinden iletişim kuran C++ Windows servisi (şemalar `schemas/` altında).
- `ui/` — Masaüstü arayüzü ve izin diyalogları için WPF bileşenleri.
- `updater/` — Sürüm kontrolü, modül indirme ve lisans yönetimi.
- `tests/` — Temel smoke testleri.

## Hızlı Başlangıç
### Windows (PowerShell)
1. Python 3.10+ kurulu olduğundan emin olun ve Depo köküne gidin.
2. PowerShell'de aşağıdaki komutu çalıştırın:
   ```powershell
   ./scripts/setup_and_run.ps1
   ```
   > İsteğe bağlı olarak `-PythonExecutable` parametresi ile farklı bir Python yolu belirtebilirsiniz.

### macOS / Linux (Bash)
1. Python 3.10+ sürümünü kullanın.
2. Yardımcı betiği çalıştırın:
   ```bash
   ./scripts/setup_and_run.sh
   ```

Her iki betik de `.venv` klasöründe sanal ortam oluşturur, `requirements.txt`
varsa bağımlılıkları yükler ve smoke testlerini (`pytest`) çalıştırır.

## Yürütülebilir Paketleme
- **Python Çekirdeği**: `harman_core.exe` için PyInstaller veya Nuitka kullanın.
- **C# Arayüzü**: .NET 8 ve Visual Studio ile WPF projelerini derleyin.
- **C++ Servisi**: `system_agent/AgentService.cpp` dosyasını MSVC ile derleyin ve
  `schemas/agent_service.proto` tanımından üretilen gRPC bağlarını ekleyin.
- **Yükleyici**: `updater/installer.iss` betiğini Inno Setup ile çalıştırarak
  bileşenleri `HarmanAI_Setup.exe` içinde paketleyin.

## Geliştirme Notları
- Python tarafında PEP 8, C++ tarafında C++17 ve C# tarafında .NET 8 yönergelerine uyun.
- Modülleri genişletirken docstring'ler ve açıklayıcı yorumlar ekleyin.
- OCR, konuşma modelleri, otomasyon kancaları ve güvenlik kontrolleri için gerçek
  entegrasyonlar ile yer tutucuları zamanla değiştirin.

## Gelecek Çalışmalar
- RAG iş akışlarını, planlama için pekiştirmeli öğrenmeyi ve gelişmiş video zekasını
  uygulayın.
- Otomatik test kapsamını, CI hatlarını ve telemetriyi genişletin.

## Lisans
Bu proje, ekli `LICENSE` dosyasında belirtilen koşullar altında sunulmaktadır.
