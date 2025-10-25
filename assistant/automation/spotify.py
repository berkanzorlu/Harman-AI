"""Spotify masaüstü uygulamasını yerel kısayollarla kontrol eder."""

from __future__ import annotations

import os
import platform
import time
import warnings
from typing import Iterable, Optional

from assistant.automation import system

try:  # pragma: no cover - opsiyonel bağımlılık
    import pyautogui  # type: ignore
except ImportError:  # pragma: no cover - opsiyonel bağımlılık
    pyautogui = None  # type: ignore

try:  # pragma: no cover - Windows'a özgü bağımlılık
    warnings.filterwarnings(
        "ignore",
        message="Revert to STA COM threading mode",
        category=UserWarning,
        module="pywinauto",
    )
    from pywinauto import Application  # type: ignore
    from pywinauto.findwindows import ElementNotFoundError  # type: ignore
except ImportError:  # pragma: no cover - opsiyonel bağımlılık
    Application = None  # type: ignore
    ElementNotFoundError = Exception  # type: ignore


WINDOWS_ONLY_MESSAGE = "Spotify kontrolü yalnızca Windows üzerinde desteklenir."


class SpotifyUnavailable(RuntimeError):
    """Spotify masaüstü uygulamasına erişilemediğinde yükseltilir."""


def _ensure_windows() -> None:
    if platform.system() != "Windows":
        raise SpotifyUnavailable(WINDOWS_ONLY_MESSAGE)


def _ensure_pyautogui() -> None:
    if pyautogui is None:
        raise SpotifyUnavailable(
            "pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın."
        )


def _connect_spotify(timeout: float = 5.0):
    """Spotify penceresini bulup odaklar."""

    _ensure_windows()
    if Application is None:
        raise SpotifyUnavailable(
            "pywinauto kütüphanesi eksik. `pip install pywinauto` komutunu çalıştırın."
        )

    def _attempt_connect() -> Optional["Application"]:
        try:
            return Application(backend="uia").connect(title_re="Spotify.*", timeout=timeout)
        except Exception:
            return None

    app = _attempt_connect()
    if app is None:
        # Kullanıcı oturumu başlatmamışsa uygulamayı çalıştırmayı deneyelim.
        try:
            os.startfile("spotify")  # type: ignore[attr-defined]
        except OSError:
            pass
        time.sleep(2.0)
        app = _attempt_connect()

    if app is None:
        raise SpotifyUnavailable("Spotify uygulaması bulunamadı. Lütfen açıp tekrar deneyin.")

    window = app.top_window()
    try:
        window.set_focus()
    except Exception:
        pass
    return window


def _send_media(key: str) -> None:
    _ensure_pyautogui()
    try:
        system.control_media(key)
    except RuntimeError as exc:  # pragma: no cover - çalışma zamanı koruması
        raise SpotifyUnavailable(f"Medya tuşu gönderilemedi: {exc}") from exc


def _invoke_button(window, patterns: Iterable[dict]) -> bool:
    for pattern in patterns:
        try:
            button = window.child_window(**pattern)
            button.click_input()
            return True
        except ElementNotFoundError:
            continue
        except Exception:
            continue
    return False


def play(query: Optional[str] = None) -> str:
    """Spotify oynatmayı tetikler veya aranan şarkıyı çalmayı dener."""

    _ensure_windows()
    if query:
        window = _connect_spotify()
        try:
            system.press_keys("ctrl", "l")
        except RuntimeError as exc:
            raise SpotifyUnavailable(f"Spotify araması başlatılamadı: {exc}") from exc
        time.sleep(0.2)
        try:
            system.type_text(query)
        except RuntimeError as exc:
            raise SpotifyUnavailable(f"Spotify araması yazılamadı: {exc}") from exc
        time.sleep(0.2)
        try:
            system.press_keys("enter")
        except RuntimeError as exc:
            raise SpotifyUnavailable(f"Spotify araması tamamlanamadı: {exc}") from exc
        time.sleep(1.0)
        try:
            system.press_keys("enter")
        except RuntimeError:
            pass
        return f"Spotify'da '{query}' arandı ve oynatılmaya çalışılıyor."

    _send_media("oynat")
    return "Spotify oynat komutu gönderildi."


def pause() -> str:
    """Spotify oynatmayı durdurur (play/pause tuşu)."""

    _ensure_windows()
    _send_media("durdur")
    return "Spotify duraklat komutu gönderildi."


def next_track() -> str:
    _ensure_windows()
    _send_media("sonraki")
    return "Sonraki şarkı komutu gönderildi."


def previous_track() -> str:
    _ensure_windows()
    _send_media("onceki")
    return "Önceki şarkı komutu gönderildi."


def add_current_track_to_favorites() -> str:
    _ensure_windows()
    window = _connect_spotify()
    # Türkçe ve İngilizce düğme etiketlerini dene.
    patterns = (
        {"title_re": ".*Beğen.*", "control_type": "Button"},
        {"title_re": ".*Like.*", "control_type": "Button"},
        {"auto_id": "like-button", "control_type": "Button"},
    )
    if _invoke_button(window, patterns):
        return "Çalan şarkı favorilere eklenmeye çalışıldı."

    # Düğme bulunamazsa klavye kısayoluna başvur.
    try:
        system.press_keys("ctrl", "shift", "b")
    except RuntimeError:
        pass
    return "Favori kısayolu gönderildi, lütfen Spotify'da kontrol edin."


def what_is_playing() -> str:
    _ensure_windows()
    window = _connect_spotify()

    # Şu an çalan alanını yakalamayı dene.
    if Application is not None:
        try:
            now_playing = window.child_window(title_re=".*Şu anda çalan.*", control_type="Group")
            labels = [ctrl.window_text().strip() for ctrl in now_playing.descendants(control_type="Text")]
            text_parts = [label for label in labels if label]
            if text_parts:
                return "Şu an çalan: " + " – ".join(dict.fromkeys(text_parts))
        except ElementNotFoundError:
            pass
        except Exception:
            pass

    title = ""
    try:
        title = window.window_text()
    except Exception:
        pass

    cleaned = title.replace("Spotify", "").replace("–", "-").strip(" -\n")
    if cleaned:
        return f"Şu an çalan: {cleaned}"

    raise SpotifyUnavailable("Çalan şarkı bilgisi alınamadı. Spotify penceresini açık tutmayı deneyin.")


__all__ = [
    "SpotifyUnavailable",
    "play",
    "pause",
    "next_track",
    "previous_track",
    "add_current_track_to_favorites",
    "what_is_playing",
]

