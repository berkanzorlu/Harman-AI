"""Lightweight status popup for Harman's voice assistant."""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

from assistant.ui.components import VoiceWave

__all__ = ["StatusPopup", "StatusPopupUnavailable"]


class StatusPopupUnavailable(RuntimeError):
    """Raised when the status popup cannot be created."""


@dataclass(frozen=True)
class _Style:
    background: str
    foreground: str
    accent: str
    border: str
    circle: str


def _candidate_config_paths() -> list[Path]:
    base = Path(__file__).resolve().parents[1] / "config" / "settings.json"
    candidates = [base]

    harman_home = os.getenv("HARMAN_HOME")
    if harman_home:
        candidates.append(Path(harman_home).expanduser() / "config.json")

    try:
        from assistant.learning.knowledge import get_storage_root  # type: ignore
    except Exception:
        get_storage_root = None  # type: ignore

    if get_storage_root is not None:
        candidates.append(get_storage_root() / "config.json")

    # Deduplicate while preserving order
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in candidates:
        try:
            resolved = path.resolve()
        except Exception:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(resolved)
    return unique


def _extract_wave_enabled(payload: Dict[str, object]) -> Optional[bool]:
    def _normalise(value: object) -> Optional[bool]:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off"}:
                return False
        return None

    ui_section = payload.get("ui")
    if isinstance(ui_section, dict):
        voice_wave = ui_section.get("voice_wave")
        if isinstance(voice_wave, dict):
            value = _normalise(voice_wave.get("enabled"))
            if value is not None:
                return value
        value = _normalise(ui_section.get("show_wave"))
        if value is not None:
            return value

    settings_section = payload.get("settings")
    if isinstance(settings_section, dict):
        value = _normalise(settings_section.get("show_wave"))
        if value is not None:
            return value

    return None


def _load_wave_preference() -> bool:
    override = os.getenv("HARMAN_SHOW_WAVE", "").strip().lower()
    if override in {"1", "true", "yes", "on"}:
        return True
    if override in {"0", "false", "no", "off"}:
        return False

    for path in _candidate_config_paths():
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        value = _extract_wave_enabled(data)
        if value is not None:
            return value

    return True


class StatusPopup:
    """Small Tkinter overlay that displays assistant status."""

    _STYLES: Dict[str, _Style] = {
        "default": _Style("#111a2f", "#e8edff", "#7c4dff", "#0b1020", "#7c4dff"),
        "boot": _Style("#111a2f", "#e8edff", "#4CAF50", "#0b1020", "#4CAF50"),
        "listening": _Style("#0f172a", "#f8fbff", "#4CAF50", "#0b1020", "#4CAF50"),
        "thinking": _Style("#1a162f", "#fff2d0", "#FFC107", "#0e1030", "#FFC107"),
        "research": _Style("#171a3f", "#e0e7ff", "#2196F3", "#0c1230", "#2196F3"),
        "working": _Style("#201335", "#f0e8ff", "#9C27B0", "#10091f", "#9C27B0"),
        "waiting": _Style("#1d2342", "#d7dcff", "#9FA8DA", "#0b1020", "#2196F3"),
        "speaking": _Style("#201335", "#f0e8ff", "#9C27B0", "#10091f", "#9C27B0"),
        "error": _Style("#2b0f1a", "#ffd7dd", "#F44336", "#14050b", "#F44336"),
    }

    def __init__(
        self,
        *,
        title: str = "Harman Durum",
        width: int = 280,
        height: int = 110,
        margin: int = 16,
    ) -> None:
        if threading.current_thread() is not threading.main_thread():
            raise StatusPopupUnavailable("Durum penceresi yalnızca ana iş parçacığında oluşturulabilir.")

        try:
            import tkinter as tk
        except Exception as exc:  # pragma: no cover - Tk may be unavailable during tests
            raise StatusPopupUnavailable("Tkinter kullanılamadı") from exc

        self._tk = tk
        self._title = title
        self._width = width
        self._height = height
        self._margin = margin
        self._visible = False
        self._wave_enabled = _load_wave_preference()
        self._root = self._initialise_root()
        self._frame: Optional[object] = None
        self._title_label: Optional[object] = None
        self._subtitle: Optional[object] = None
        self._circle: Optional[object] = None
        self._wave: Optional[VoiceWave] = None
        self._build_contents()

    # Public API -----------------------------------------------------

    def show(self, message: str, *, tone: str = "default") -> None:
        """Display ``message`` using the given tone."""

        if not message:
            self.hide()
            return
        if self._subtitle is None:
            return
        self._apply_style(tone)
        self._subtitle.configure(text=message)
        if self._wave is not None:
            self._wave.set_active(tone == "speaking")
        self._show_window()
        self._pump_events()

    def hide(self) -> None:
        """Hide the popup window."""

        if self._root is None:
            return
        self._root.withdraw()
        self._visible = False
        if self._wave is not None:
            self._wave.set_active(False)
        self._pump_events()

    def stop(self) -> None:
        """Destroy the popup window."""

        if self._root is None:
            return
        try:
            self._root.destroy()
        except Exception:
            pass
        finally:
            self._root = None
            self._frame = None
            self._title_label = None
            self._subtitle = None
            self._circle = None
            if self._wave is not None:
                self._wave.destroy()
                self._wave = None

    # Internal helpers ------------------------------------------------

    def _initialise_root(self):  # pragma: no cover - UI not unit-tested
        tk = self._tk
        root = tk.Tk()
        root.withdraw()
        root.overrideredirect(True)
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            root.attributes("-alpha", 0.9)
        except tk.TclError:
            pass
        root.configure(bg=self._STYLES["default"].border)
        root.title(self._title)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", lambda: None)
        return root

    def _build_contents(self) -> None:  # pragma: no cover - UI not unit-tested
        if self._root is None:
            return
        tk = self._tk
        style = self._STYLES["default"]
        frame = tk.Frame(self._root, bg=style.background, padx=18, pady=14, bd=0, highlightthickness=0)
        frame.pack(fill="both", expand=True)

        circle_canvas = tk.Canvas(frame, width=22, height=22, highlightthickness=0, bg=style.background)
        circle_canvas.pack(anchor="w", pady=(0, 6))
        circle_canvas.create_oval(3, 3, 19, 19, fill=style.circle, outline="")

        title_label = tk.Label(
            frame,
            text=self._title,
            font=("Segoe UI", 14, "bold"),
            fg=style.accent,
            bg=style.background,
        )
        title_label.pack(anchor="w")

        subtitle = tk.Label(
            frame,
            text="Harman sizi dinliyor...",
            font=("Segoe UI", 11),
            fg=style.foreground,
            bg=style.background,
            wraplength=self._width - 48,
            justify="left",
        )
        subtitle.pack(anchor="w", pady=(4, 0))

        if self._wave_enabled:
            wave_width = max(180, self._width - 56)
            self._wave = VoiceWave(
                tk,
                frame,
                width=wave_width,
                height=54,
                background=style.background,
            )
            self._wave.pack(anchor="center", pady=(12, 0))

        self._frame = frame
        self._title_label = title_label
        self._subtitle = subtitle
        self._circle = circle_canvas

    def _apply_style(self, tone: str) -> None:
        if (
            self._root is None
            or self._frame is None
            or self._subtitle is None
            or self._title_label is None
            or self._circle is None
        ):
            return
        style = self._STYLES.get(tone, self._STYLES["default"])
        self._frame.configure(bg=style.background)
        self._subtitle.configure(bg=style.background, fg=style.foreground)
        self._title_label.configure(bg=style.background, fg=style.accent)
        self._circle.configure(bg=style.background)
        self._circle.delete("all")
        self._circle.create_oval(3, 3, 19, 19, fill=style.circle, outline="")
        self._root.configure(bg=style.border)
        if self._wave is not None:
            self._wave.canvas.configure(bg=style.background)

    def _show_window(self) -> None:
        if self._root is None:
            return
        self._root.update_idletasks()
        screen_w = self._root.winfo_screenwidth()
        x_pos = max(0, screen_w - self._width - self._margin)
        y_pos = self._margin
        geometry = f"{self._width}x{self._height}+{x_pos}+{y_pos}"
        self._root.geometry(geometry)
        self._root.deiconify()
        try:
            self._root.lift()
        except Exception:
            pass
        self._visible = True

    def _pump_events(self) -> None:
        if self._root is None:
            return
        try:
            self._root.update_idletasks()
            self._root.update()
        except Exception:
            pass

    def __del__(self) -> None:  # pragma: no cover - best-effort cleanup
        try:
            self.stop()
        except Exception:
            pass
