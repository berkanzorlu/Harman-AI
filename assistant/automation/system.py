"""System level helpers (clipboard, screenshots, etc.)."""

from __future__ import annotations

"""System level helpers (clipboard, screenshots, medya ve giriş kontrolleri)."""

import platform
import subprocess
from pathlib import Path

try:  # pragma: no cover - optional dependency
    import pyperclip
except ImportError:  # pragma: no cover - optional dependency
    pyperclip = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import pyautogui
    try:
        from pyautogui import FailSafeException  # type: ignore
    except Exception:  # pragma: no cover - PyAutoGUI versions without explicit import
        FailSafeException = Exception  # type: ignore
    else:  # pragma: no branch - configuration executed once
        # PyAutoGUI'nin güvenlik kısayolu Alt+F4 gibi komutlarda uygulamayı sonlandırmaması
        # için güvenlik özelliğini kapatıyoruz. Fail-safe tetiklenirse yakalayıp kullanıcıya
        # hata mesajı döndürüyoruz.
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = 0.0
except ImportError:  # pragma: no cover - optional dependency
    pyautogui = None  # type: ignore
    FailSafeException = Exception  # type: ignore

try:  # pragma: no cover - optional dependency
    from comtypes import CLSCTX_ALL
    from ctypes import POINTER, cast
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
except ImportError:  # pragma: no cover - optional dependency
    CLSCTX_ALL = None  # type: ignore
    AudioUtilities = None  # type: ignore
    IAudioEndpointVolume = None  # type: ignore
    cast = None  # type: ignore
    POINTER = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import ctypes
    from ctypes import wintypes
except Exception:  # pragma: no cover - optional availability
    ctypes = None  # type: ignore
    wintypes = None  # type: ignore


WINDOWS_ONLY_MESSAGE = "Bu özellik yalnızca Windows üzerinde kullanılabilir."
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def copy_to_clipboard(text: str) -> None:
    if pyperclip is None:
        raise RuntimeError("pyperclip kütüphanesi eksik. `pip install pyperclip` komutunu çalıştırın.")
    pyperclip.copy(text)


def read_clipboard() -> str:
    if pyperclip is None:
        raise RuntimeError("pyperclip kütüphanesi eksik. `pip install pyperclip` komutunu çalıştırın.")
    return pyperclip.paste()


def take_screenshot(path: str) -> Path:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    output = Path(path)
    screenshot = pyautogui.screenshot()
    screenshot.save(output)
    return output


def control_media(action: str) -> None:
    """Send common media key presses (play/pause, next, etc.)."""

    if platform.system() != "Windows":
        raise RuntimeError(WINDOWS_ONLY_MESSAGE)
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")

    normalized = action.strip().lower().replace(" ", "_")
    key_map = {
        "oynat": "playpause",
        "oynat_dur": "playpause",
        "durdur": "playpause",
        "durdurur": "playpause",
        "duraklat": "playpause",
        "sonraki": "nexttrack",
        "ileri": "nexttrack",
        "onceki": "prevtrack",
        "geri": "prevtrack",
        "sesi_artir": "volumeup",
        "sesi_azalt": "volumedown",
        "sessiz": "volumemute",
    }

    key = key_map.get(normalized, normalized)
    try:
        pyautogui.press(key)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(f"Medya tuşu gönderilemedi: {exc}") from exc


def _ensure_endpoint() -> "IAudioEndpointVolume":
    if platform.system() != "Windows":
        raise RuntimeError(WINDOWS_ONLY_MESSAGE)
    if AudioUtilities is None or IAudioEndpointVolume is None or CLSCTX_ALL is None or cast is None or POINTER is None:
        raise RuntimeError(
            "pycaw/comtypes kütüphaneleri eksik. `pip install pycaw comtypes` komutunu çalıştırın."
        )
    devices = AudioUtilities.GetSpeakers()
    if devices is None:
        raise RuntimeError("Varsayılan ses çıkış aygıtı bulunamadı.")

    activate = getattr(devices, "Activate", None)
    if activate is None:
        raw_device = getattr(devices, "_ctl", None) or getattr(devices, "_device", None)
        if raw_device is None or not hasattr(raw_device, "Activate"):
            raise RuntimeError("Ses aygıtı arayüzü etkinleştirilemedi. Pycaw kurulumu eksik olabilir.")
        activate = raw_device.Activate

    interface = activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    endpoint = cast(interface, POINTER(IAudioEndpointVolume))
    return endpoint


def get_system_volume() -> float:
    """Return the current master volume as a percentage."""

    endpoint = _ensure_endpoint()
    try:
        scalar = float(endpoint.GetMasterVolumeLevelScalar())
    finally:
        try:
            endpoint.Release()
        except AttributeError:  # pragma: no cover - release best effort
            pass
    return max(0.0, min(100.0, round(scalar * 100.0, 1)))


def set_system_volume(percent: float) -> float:
    """Set master volume to ``percent`` (0-100) and return the new level."""

    endpoint = _ensure_endpoint()
    clamped = max(0.0, min(100.0, float(percent))) / 100.0
    try:
        endpoint.SetMasterVolumeLevelScalar(clamped, None)
        scalar = float(endpoint.GetMasterVolumeLevelScalar())
    finally:
        try:
            endpoint.Release()
        except AttributeError:  # pragma: no cover - release best effort
            pass
    return max(0.0, min(100.0, round(scalar * 100.0, 1)))


def adjust_system_volume(delta: float) -> float:
    """Change the master volume by ``delta`` percent and return the new level."""

    current = get_system_volume()
    return set_system_volume(current + float(delta))


def schedule_restart(delay_seconds: int) -> None:
    if platform.system() != "Windows":
        raise RuntimeError(WINDOWS_ONLY_MESSAGE)
    seconds = max(0, int(delay_seconds))
    try:
        subprocess.run(
            ["shutdown", "/r", "/t", str(seconds)],
            check=True,
            creationflags=_CREATE_NO_WINDOW,
        )
    except FileNotFoundError as exc:  # pragma: no cover - Windows specific
        raise RuntimeError("shutdown komutu bulunamadı.") from exc
    except subprocess.CalledProcessError as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(f"Yeniden başlatma komutu çalıştırılamadı: {exc}") from exc


def run_powershell(command: str, wait: bool = True) -> str:
    if platform.system() != "Windows":
        raise RuntimeError(WINDOWS_ONLY_MESSAGE)
    command = command.strip()
    if not command:
        raise RuntimeError("Çalıştırılacak PowerShell komutu boş olamaz.")
    utf8_prefix = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$OutputEncoding=[System.Text.Encoding]::UTF8;"
    )
    if "[System.Windows.Forms" in command and "Add-Type" not in command:
        command = "Add-Type -AssemblyName System.Windows.Forms;" + command
    args = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        utf8_prefix + command,
    ]
    if wait:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        if completed.returncode != 0:
            stderr = (completed.stderr or completed.stdout or "").strip()
            raise RuntimeError(f"PowerShell komutu hata döndürdü ({completed.returncode}): {stderr}")
        output = (completed.stdout or completed.stderr or "").strip()
        return output
    subprocess.Popen(args, creationflags=_CREATE_NO_WINDOW)
    return "Komut arka planda çalıştırıldı."


def move_mouse(x: float, y: float, duration: float = 0.0) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    try:
        pyautogui.moveTo(x, y, duration=duration or 0.0)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise _handle_pyautogui_exception(exc)


def click_mouse(button: str = "left", clicks: int = 1, interval: float = 0.0) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    normalized = button.lower()
    if normalized not in {"left", "right", "middle"}:
        normalized = "left"
    try:
        pyautogui.click(button=normalized, clicks=max(1, clicks), interval=max(0.0, interval))
    except Exception as exc:  # pragma: no cover - runtime guard
        raise _handle_pyautogui_exception(exc)


def scroll_mouse(amount: int) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    try:
        pyautogui.scroll(amount)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise _handle_pyautogui_exception(exc)


def type_text(text: str, interval: float = 0.02) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    try:
        pyautogui.write(text, interval=interval)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise _handle_pyautogui_exception(exc)


def press_keys(*keys: str) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    normalized = [key.strip().lower() for key in keys if key]
    if not normalized:
        raise RuntimeError("Gönderilecek tuş bulunamadı.")
    combo = [key.replace("altgr", "alt") for key in normalized]
    if {"alt", "f4"} <= set(combo):
        close_foreground_window()
        return
    try:
        if len(combo) == 1:
            pyautogui.press(combo[0])
        else:
            pyautogui.hotkey(*combo)
    except Exception as exc:  # pragma: no cover - runtime guard
        raise _handle_pyautogui_exception(exc)


def _handle_pyautogui_exception(exc: Exception) -> RuntimeError:
    if "FailSafe" in exc.__class__.__name__ or (
        "fail-safe" in str(exc).lower()
    ) or ("mouse" in str(exc).lower() and "corner" in str(exc).lower()):
        return RuntimeError(
            "Güvenlik nedeniyle otomasyon iptal edildi; fareyi ekranın sol üst köşesine götürdünüz."
        )
    if FailSafeException is not None and isinstance(exc, FailSafeException):
        return RuntimeError(
            "Güvenlik nedeniyle otomasyon iptal edildi; fareyi ekranın sol üst köşesine götürdünüz."
        )
    return RuntimeError(f"Otomasyon işlemi başarısız oldu: {exc}")


def close_foreground_window() -> None:
    if platform.system() != "Windows":
        raise RuntimeError(WINDOWS_ONLY_MESSAGE)
    if ctypes is None or wintypes is None:
        raise RuntimeError("Windows API erişimi için ctypes modülü gerekli.")

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    try:
        user32.SetProcessDPIAware()  # type: ignore[attr-defined]
    except AttributeError:  # pragma: no cover - older Windows versions
        pass

    foreground = user32.GetForegroundWindow()
    if not foreground:
        raise RuntimeError("Ön planda kapatılacak pencere bulunamadı.")

    console = kernel32.GetConsoleWindow()
    if console and foreground == console:
        raise RuntimeError("Asistanın çalıştığı pencereyi kapatamazsınız.")

    WM_CLOSE = 0x0010
    result = user32.PostMessageW(foreground, WM_CLOSE, 0, 0)
    if result == 0:
        raise RuntimeError("Pencere kapatma isteği gönderilemedi.")



__all__ = [
    "copy_to_clipboard",
    "read_clipboard",
    "take_screenshot",
    "control_media",
    "move_mouse",
    "click_mouse",
    "scroll_mouse",
    "type_text",
    "press_keys",
    "close_foreground_window",
    "get_system_volume",
    "set_system_volume",
    "adjust_system_volume",
    "schedule_restart",
    "run_powershell",
]
