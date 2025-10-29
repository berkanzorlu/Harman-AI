"""Wake-word overlay that animates a neon voice wave near the bottom of the screen."""

from __future__ import annotations

import json
import math
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

from assistant.ui.components.voice_wave import VoiceWave

DEFAULT_OVERLAY_BG = "#050A1A"

__all__ = ["VoiceWakeOverlay", "VoiceWakeOverlayUnavailable"]


class VoiceWakeOverlayUnavailable(RuntimeError):
    """Raised when the wake overlay cannot be created."""


@dataclass(frozen=True)
class _OverlayConfig:
    enabled: bool = True
    width_ratio: float = 0.4
    height: int = 100
    center_ratio: float = 0.68
    idle_timeout_ms: int = 2000
    wake_flash_ms: int = 1800
    active_alpha: float = 0.75
    idle_alpha: float = 0.0
    slide_offset: float = 70.0
    background: str = DEFAULT_OVERLAY_BG


def _candidate_config_paths() -> list[Path]:
    base = Path(__file__).resolve().parents[2] / "config" / "settings.json"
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


def _extract_overlay_settings(payload: Dict[str, object]) -> Optional[Dict[str, object]]:
    ui_section = payload.get("ui")
    if isinstance(ui_section, dict):
        overlay = ui_section.get("wake_overlay")
        if isinstance(overlay, dict):
            return overlay
    settings_section = payload.get("settings")
    if isinstance(settings_section, dict):
        overlay = settings_section.get("wake_overlay")
        if isinstance(overlay, dict):
            return overlay
    return None


def _coerce_bool(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _load_overlay_config() -> _OverlayConfig:
    env_override = os.getenv("HARMAN_WAKE_OVERLAY", "").strip().lower()
    enabled: Optional[bool] = None
    if env_override:
        if env_override in {"1", "true", "yes", "on"}:
            enabled = True
        elif env_override in {"0", "false", "no", "off"}:
            enabled = False

    settings: Dict[str, object] = {}
    for path in _candidate_config_paths():
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, dict):
            overlay_data = _extract_overlay_settings(data)
            if overlay_data:
                settings.update(overlay_data)

    defaults = _OverlayConfig()
    enabled_value = enabled if enabled is not None else _coerce_bool(settings.get("enabled"), defaults.enabled)
    background_value = str(settings.get("background", defaults.background)).strip()
    if not background_value:
        background_value = defaults.background

    return _OverlayConfig(
        enabled=enabled_value,
        width_ratio=float(settings.get("width_ratio", defaults.width_ratio)),
        height=int(settings.get("height", defaults.height)),
        center_ratio=float(settings.get("center_ratio", defaults.center_ratio)),
        idle_timeout_ms=int(settings.get("idle_timeout_ms", defaults.idle_timeout_ms)),
        wake_flash_ms=int(settings.get("wake_flash_ms", defaults.wake_flash_ms)),
        active_alpha=float(settings.get("active_alpha", defaults.active_alpha)),
        idle_alpha=float(settings.get("idle_alpha", defaults.idle_alpha)),
        slide_offset=float(settings.get("slide_offset", defaults.slide_offset)),
        background=background_value,
    )


class VoiceWakeOverlay:
    """Bottom-center overlay that animates when the wake word is heard."""

    def __init__(self) -> None:
        if threading.current_thread() is not threading.main_thread():
            raise VoiceWakeOverlayUnavailable("Uyandırma katmanı yalnızca ana iş parçacığında oluşturulabilir.")

        try:
            import tkinter as tk
        except Exception as exc:  # pragma: no cover - runtime guard
            raise VoiceWakeOverlayUnavailable("Tkinter kullanılamadı") from exc

        self._tk = tk
        self._config = _load_overlay_config()
        if not self._config.enabled:
            raise VoiceWakeOverlayUnavailable("Uyandırma katmanı devre dışı bırakıldı")

        self._base_bg = self._config.background or DEFAULT_OVERLAY_BG
        self._window = tk.Toplevel()
        self._window.withdraw()
        self._window.overrideredirect(True)
        self._window.attributes("-topmost", True)
        self._window.attributes("-alpha", 0.0)
        try:
            self._window.configure(bg=self._base_bg)
        except Exception:
            self._base_bg = DEFAULT_OVERLAY_BG
            self._window.configure(bg=self._base_bg)

        screen_w = self._window.winfo_screenwidth()
        screen_h = self._window.winfo_screenheight()
        width = int(screen_w * max(0.25, min(self._config.width_ratio, 0.9)))
        height = max(60, self._config.height)
        self._width = width
        self._height = height
        self._left = int((screen_w - width) / 2)
        center_ratio = min(0.92, max(0.5, self._config.center_ratio))
        self._center_y = int(screen_h * center_ratio)
        self._slide_offset = max(20.0, float(self._config.slide_offset))

        container = tk.Frame(self._window, bg=self._base_bg, bd=0, highlightthickness=0)
        container.pack(fill="both", expand=True)

        self._wave = VoiceWave(
            tk,
            container,
            width=width,
            height=height,
            background=self._base_bg,
            colors=("#007BFF", "#8A2BE2", "#FF3CAC"),
            bars=6,
        )
        self._wave.canvas.configure(
            bd=0,
            highlightthickness=0,
        )
        self._wave.canvas.pack(fill="both", expand=True)
        self._wave.set_enabled(True)

        self._visible = False
        self._listening = False
        self._current_alpha = 0.0
        self._target_alpha = 0.0
        self._current_offset = self._slide_offset
        self._animation_job: Optional[str] = None
        self._fade_job: Optional[str] = None
        self._idle_job: Optional[str] = None
        self._breath_job: Optional[str] = None
        self._breath_phase = 0.0
        self._wake_flash_job: Optional[str] = None

        self._update_geometry()

    # ------------------------------------------------------------------
    def destroy(self) -> None:
        self._cancel_all()
        try:
            self._window.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------------
    def on_wake_detected(self) -> None:
        self._listening = True
        self._ensure_visible()
        self._start_animation(self._config.active_alpha, 0.0, duration=260)
        self._wave.set_active(True)
        self._start_breath()
        self._schedule_idle(self._config.idle_timeout_ms)
        self._trigger_flash()

    # ------------------------------------------------------------------
    def set_listening(self, active: bool) -> None:
        if active:
            self._listening = True
            self._ensure_visible()
            self._start_animation(self._config.active_alpha, 0.0, duration=240)
            self._wave.set_active(True)
            self._start_breath()
            self._schedule_idle(self._config.idle_timeout_ms)
        else:
            self._listening = False
            self._stop_breath()
            self._wave.set_active(False)
            self._schedule_idle(self._config.idle_timeout_ms)

    # ------------------------------------------------------------------
    def hide_immediately(self) -> None:
        self._listening = False
        self._stop_breath()
        self._wave.set_active(False)
        self._cancel_idle()
        self._start_animation(0.0, self._slide_offset, duration=220)
        self._schedule_withdraw(220)

    # ------------------------------------------------------------------
    def _ensure_visible(self) -> None:
        if self._visible:
            return
        self._window.deiconify()
        self._window.lift()
        self._visible = True
        self._current_alpha = 0.0
        self._target_alpha = 0.0
        self._current_offset = self._slide_offset
        self._window.attributes("-alpha", 0.0)
        self._update_geometry()

    # ------------------------------------------------------------------
    def _trigger_flash(self) -> None:
        if self._wake_flash_job is not None:
            try:
                self._window.after_cancel(self._wake_flash_job)
            except Exception:
                pass
            self._wake_flash_job = None
        self._window.configure(bg=self._base_bg)
        self._wake_flash_job = self._window.after(self._config.wake_flash_ms, self._clear_flash)

    # ------------------------------------------------------------------
    def _clear_flash(self) -> None:
        self._wake_flash_job = None

    # ------------------------------------------------------------------
    def _schedule_idle(self, delay_ms: int) -> None:
        self._cancel_idle()
        self._idle_job = self._window.after(delay_ms, self._fade_out)

    # ------------------------------------------------------------------
    def _cancel_idle(self) -> None:
        if self._idle_job is not None:
            try:
                self._window.after_cancel(self._idle_job)
            except Exception:
                pass
            self._idle_job = None

    # ------------------------------------------------------------------
    def _fade_out(self) -> None:
        self._idle_job = None
        self._listening = False
        self._stop_breath()
        self._wave.set_active(False)
        self._start_animation(self._config.idle_alpha, self._slide_offset, duration=320)
        self._schedule_withdraw(360)

    # ------------------------------------------------------------------
    def _schedule_withdraw(self, delay_ms: int) -> None:
        if self._fade_job is not None:
            try:
                self._window.after_cancel(self._fade_job)
            except Exception:
                pass
        self._fade_job = self._window.after(delay_ms, self._withdraw)

    # ------------------------------------------------------------------
    def _withdraw(self) -> None:
        self._fade_job = None
        try:
            self._window.withdraw()
        except Exception:
            pass
        self._visible = False

    # ------------------------------------------------------------------
    def _start_animation(self, target_alpha: float, target_offset: float, *, duration: int) -> None:
        self._target_alpha = max(0.0, min(1.0, target_alpha))
        steps = max(1, duration // 16)
        start_alpha = self._current_alpha
        start_offset = self._current_offset

        if self._animation_job is not None:
            try:
                self._window.after_cancel(self._animation_job)
            except Exception:
                pass
            self._animation_job = None

        def _step(index: int) -> None:
            fraction = index / steps
            eased = 1 - (1 - fraction) ** 3
            self._current_alpha = start_alpha + (self._target_alpha - start_alpha) * eased
            self._current_offset = start_offset + (target_offset - start_offset) * eased
            self._window.attributes("-alpha", max(0.0, min(1.0, self._current_alpha)))
            self._update_geometry()
            if index >= steps:
                self._animation_job = None
            else:
                self._animation_job = self._window.after(16, lambda: _step(index + 1))

        _step(1)

    # ------------------------------------------------------------------
    def _start_breath(self) -> None:
        if self._breath_job is not None:
            return

        def _tick() -> None:
            if not self._listening:
                self._breath_job = None
                return
            self._breath_phase = (self._breath_phase + 0.09) % (2 * math.pi)
            modulation = 0.05 * math.sin(self._breath_phase)
            alpha = max(0.0, min(1.0, self._target_alpha + modulation))
            self._window.attributes("-alpha", alpha)
            self._breath_job = self._window.after(120, _tick)

        _tick()

    # ------------------------------------------------------------------
    def _stop_breath(self) -> None:
        if self._breath_job is not None:
            try:
                self._window.after_cancel(self._breath_job)
            except Exception:
                pass
            self._breath_job = None
            self._breath_phase = 0.0

    # ------------------------------------------------------------------
    def _cancel_all(self) -> None:
        for job in (self._animation_job, self._fade_job, self._idle_job, self._breath_job, self._wake_flash_job):
            if job is None:
                continue
            try:
                self._window.after_cancel(job)
            except Exception:
                pass
        self._animation_job = None
        self._fade_job = None
        self._idle_job = None
        self._breath_job = None
        self._wake_flash_job = None

    # ------------------------------------------------------------------
    def _update_geometry(self) -> None:
        y_center = int(self._center_y + self._current_offset)
        y_pos = max(0, y_center - (self._height // 2))
        self._window.geometry(f"{self._width}x{self._height}+{self._left}+{y_pos}")

