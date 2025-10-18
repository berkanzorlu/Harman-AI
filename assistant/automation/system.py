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
except ImportError:  # pragma: no cover - optional dependency
    pyautogui = None  # type: ignore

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
    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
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
    args = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        command,
    ]
    if wait:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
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
    pyautogui.moveTo(x, y, duration=duration or 0.0)


def click_mouse(button: str = "left", clicks: int = 1, interval: float = 0.0) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    normalized = button.lower()
    if normalized not in {"left", "right", "middle"}:
        normalized = "left"
    pyautogui.click(button=normalized, clicks=max(1, clicks), interval=max(0.0, interval))


def scroll_mouse(amount: int) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    pyautogui.scroll(amount)


def type_text(text: str, interval: float = 0.02) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    pyautogui.write(text, interval=interval)


def press_keys(*keys: str) -> None:
    if pyautogui is None:
        raise RuntimeError("pyautogui kütüphanesi eksik. `pip install pyautogui` komutunu çalıştırın.")
    normalized = [key.strip().lower() for key in keys if key]
    if not normalized:
        raise RuntimeError("Gönderilecek tuş bulunamadı.")
    if len(normalized) == 1:
        pyautogui.press(normalized[0])
    else:
        pyautogui.hotkey(*normalized)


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
    "get_system_volume",
    "set_system_volume",
    "adjust_system_volume",
    "schedule_restart",
    "run_powershell",
]

