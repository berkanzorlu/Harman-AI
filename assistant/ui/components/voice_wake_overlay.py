"""Siri-style wake overlay with threaded wave animation for Harman AI."""

from __future__ import annotations

import json
import math
import os
import queue
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

DEFAULT_COLORS: Tuple[str, str, str] = ("#007BFF", "#8A2BE2", "#FF3CAC")
DEFAULT_BACKGROUND = "#050A1A"

__all__ = ["VoiceWakeOverlay", "VoiceWakeOverlayUnavailable"]


class VoiceWakeOverlayUnavailable(RuntimeError):
    """Raised when the wake overlay cannot be created."""


@dataclass(frozen=True)
class _OverlayConfig:
    enabled: bool = True
    width_ratio: float = 0.4
    height: int = 100
    center_ratio: float = 0.68
    slide_offset: float = 120.0
    active_alpha: float = 0.8
    idle_alpha: float = 0.0
    idle_timeout_ms: int = 10_000
    fade_duration_ms: int = 600
    colors: Tuple[str, str, str] = DEFAULT_COLORS
    wave_count: int = 6
    amplitude: float = 32.0
    amplitude_variation: float = 18.0
    speed_min: float = 2.2
    speed_max: float = 3.6
    background: str = DEFAULT_BACKGROUND


def _iter_config_paths() -> Iterable[Path]:
    base = Path(__file__).resolve().parents[2] / "config" / "settings.json"
    yield base

    harman_home = os.getenv("HARMAN_HOME")
    if harman_home:
        yield Path(harman_home).expanduser() / "config.json"

    try:
        from assistant.learning.knowledge import get_storage_root  # type: ignore
    except Exception:  # pragma: no cover - optional dependency
        get_storage_root = None  # type: ignore

    if get_storage_root is not None:
        yield get_storage_root() / "config.json"


def _load_overlay_config() -> _OverlayConfig:
    payload: Dict[str, object] = {}
    show_wave = True

    for path in _iter_config_paths():
        try:
            resolved = path.resolve()
        except Exception:
            continue
        if not resolved.exists():
            continue
        try:
            data = json.loads(resolved.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue

        ui_section = data.get("ui") if isinstance(data.get("ui"), dict) else None
        if isinstance(ui_section, dict):
            if "show_wave" in ui_section:
                show_wave = bool(ui_section.get("show_wave"))
            overlay_section = ui_section.get("wake_overlay")
            if isinstance(overlay_section, dict):
                payload.update(overlay_section)

        settings_section = data.get("settings")
        if isinstance(settings_section, dict):
            overlay_section = settings_section.get("wake_overlay")
            if isinstance(overlay_section, dict):
                payload.update(overlay_section)

    defaults = _OverlayConfig()

    enabled = bool(payload.get("enabled", defaults.enabled) and show_wave)
    width_ratio = float(payload.get("width_ratio", defaults.width_ratio))
    height = int(payload.get("height", defaults.height))
    center_ratio = float(payload.get("center_ratio", defaults.center_ratio))
    slide_offset = float(payload.get("slide_offset", defaults.slide_offset))
    active_alpha = float(payload.get("active_alpha", defaults.active_alpha))
    idle_alpha = float(payload.get("idle_alpha", defaults.idle_alpha))
    idle_timeout_ms = int(payload.get("idle_timeout_ms", defaults.idle_timeout_ms))
    fade_duration_ms = int(payload.get("fade_duration_ms", defaults.fade_duration_ms))
    wave_count = int(payload.get("wave_count", defaults.wave_count))
    amplitude = float(payload.get("amplitude", defaults.amplitude))
    amplitude_variation = float(payload.get("amplitude_variation", defaults.amplitude_variation))
    speed_min = float(payload.get("speed_min", defaults.speed_min))
    speed_max = float(payload.get("speed_max", defaults.speed_max))
    background = str(payload.get("background", defaults.background)).strip() or DEFAULT_BACKGROUND

    colors = payload.get("colors")
    if isinstance(colors, Sequence) and colors:
        parsed: List[str] = []
        for entry in colors:
            if isinstance(entry, str) and entry.strip():
                parsed.append(entry.strip())
        if len(parsed) >= 2:
            color_tuple = tuple(parsed[:3]) if len(parsed) >= 3 else (parsed[0], parsed[1], parsed[1])
        else:
            color_tuple = defaults.colors
    else:
        color_tuple = defaults.colors

    return _OverlayConfig(
        enabled=enabled,
        width_ratio=width_ratio,
        height=height,
        center_ratio=center_ratio,
        slide_offset=slide_offset,
        active_alpha=active_alpha,
        idle_alpha=idle_alpha,
        idle_timeout_ms=idle_timeout_ms,
        fade_duration_ms=fade_duration_ms,
        colors=color_tuple,
        wave_count=wave_count,
        amplitude=amplitude,
        amplitude_variation=amplitude_variation,
        speed_min=speed_min,
        speed_max=speed_max,
        background=background,
    )


def _hex_to_rgb(value: str) -> Tuple[int, int, int]:
    value = value.lstrip("#")
    if len(value) == 6:
        r = int(value[0:2], 16)
        g = int(value[2:4], 16)
        b = int(value[4:6], 16)
        return r, g, b
    raise ValueError("Invalid hex colour")


def _rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    r, g, b = rgb
    return f"#{r:02X}{g:02X}{b:02X}"


def _blend(a: Tuple[int, int, int], b: Tuple[int, int, int], fraction: float) -> Tuple[int, int, int]:
    return (
        int(a[0] + (b[0] - a[0]) * fraction),
        int(a[1] + (b[1] - a[1]) * fraction),
        int(a[2] + (b[2] - a[2]) * fraction),
    )


def _build_palette(colors: Tuple[str, str, str], count: int) -> List[str]:
    start, mid, end = colors if len(colors) == 3 else (colors[0], colors[0], colors[-1])
    start_rgb = _hex_to_rgb(start)
    mid_rgb = _hex_to_rgb(mid)
    end_rgb = _hex_to_rgb(end)
    palette: List[str] = []
    for index in range(count):
        fraction = index / max(1, count - 1)
        if fraction < 0.5:
            local = fraction / 0.5
            colour = _blend(start_rgb, mid_rgb, local)
        else:
            local = (fraction - 0.5) / 0.5
            colour = _blend(mid_rgb, end_rgb, local)
        palette.append(_rgb_to_hex(colour))
    return palette


class _WaveThread(threading.Thread):
    """Generates sine wave coordinates on a background thread."""

    def __init__(
        self,
        wave_id: int,
        width: int,
        height: int,
        base_amplitude: float,
        speed: float,
        color: str,
        update_queue: "queue.Queue[Tuple[int, List[float], str]]",
        running: threading.Event,
        scale_getter,
    ) -> None:
        super().__init__(daemon=True)
        self.wave_id = wave_id
        self.width = width
        self.height = height
        self.base_amplitude = base_amplitude
        self.speed = speed
        self.color = color
        self._queue = update_queue
        self._running = running
        self._scale_getter = scale_getter
        self._phase = random.uniform(0.0, math.tau)
        self._interval = 0.025

    def run(self) -> None:  # pragma: no cover - relies on real-time animation
        center = self.height / 2
        frequency = (math.pi * 2) / max(1.0, self.width)
        step = 4
        while self._running.is_set():
            scale = self._scale_getter()
            amplitude = max(0.0, self.base_amplitude * scale)
            coords: List[float] = []
            if amplitude > 0.05:
                for x in range(0, self.width + step, step):
                    radians = (x + self._phase) * frequency
                    y = center + math.sin(radians) * amplitude
                    coords.extend((x, y))
            self._queue.put((self.wave_id, coords, self.color))
            self._phase += self.speed
            time.sleep(self._interval)


class VoiceWakeOverlay:
    """Siri-inspired wake overlay rendered via Tkinter."""

    def __init__(self) -> None:
        if threading.current_thread() is not threading.main_thread():
            raise VoiceWakeOverlayUnavailable(
                "VoiceWakeOverlay must be created on the main thread."
            )

        try:
            import tkinter as tk
        except Exception as exc:  # pragma: no cover - runtime guard
            raise VoiceWakeOverlayUnavailable("Tkinter kullanılamadı") from exc

        self._tk = tk
        self._config = _load_overlay_config()
        if not self._config.enabled:
            raise VoiceWakeOverlayUnavailable("Uyandırma katmanı devre dışı bırakıldı")

        self._window = tk.Toplevel()
        self._window.withdraw()
        self._window.overrideredirect(True)
        self._window.attributes("-topmost", True)
        self._window.attributes("-alpha", 0.0)
        bg_colour = self._config.background or DEFAULT_BACKGROUND
        try:
            self._window.configure(bg=bg_colour)
        except Exception:
            bg_colour = DEFAULT_BACKGROUND
            self._window.configure(bg=bg_colour)
        self._background = bg_colour

        screen_w = self._window.winfo_screenwidth()
        screen_h = self._window.winfo_screenheight()
        self._width = int(screen_w * max(0.2, min(self._config.width_ratio, 0.85)))
        self._height = max(80, self._config.height)
        self._left = int((screen_w - self._width) / 2)
        center_ratio = min(0.92, max(0.55, self._config.center_ratio))
        self._center_y = int(screen_h * center_ratio)
        self._slide_offset = max(30.0, self._config.slide_offset)

        self._canvas = tk.Canvas(
            self._window,
            width=self._width,
            height=self._height,
            bg=self._background,
            bd=0,
            highlightthickness=0,
        )
        self._canvas.pack(fill="both", expand=True)

        self._visible = False
        self._listening = False
        self._speaking = False
        self._current_alpha = 0.0
        self._target_alpha = 0.0
        self._current_offset = self._slide_offset
        self._animation_job: Optional[str] = None
        self._fade_job: Optional[str] = None
        self._idle_job: Optional[str] = None
        self._scale_job: Optional[str] = None
        self._breath_job: Optional[str] = None
        self._process_job: Optional[str] = None

        self._wave_lines: List[int] = []
        palette = _build_palette(self._config.colors, self._config.wave_count)
        step = self._width // max(1, self._config.wave_count)
        for index in range(self._config.wave_count):
            colour = palette[index % len(palette)]
            x0 = index * step
            line = self._canvas.create_line(
                x0,
                self._height / 2,
                x0 + step,
                self._height / 2,
                fill=colour,
                width=6,
                capstyle=tk.ROUND,
                smooth=True,
            )
            self._canvas.itemconfig(line, splinesteps=24)
            self._wave_lines.append(line)

        self._running = threading.Event()
        self._running.set()
        self._update_queue: "queue.Queue[Tuple[int, List[float], str]]" = queue.Queue()
        self._wave_scale_lock = threading.Lock()
        self._wave_scale_current = 0.0
        self._wave_scale_target = 0.0
        self._wave_breath = 0.0
        self._breath_phase = 0.0

        def _scale_getter() -> float:
            with self._wave_scale_lock:
                return max(0.0, self._wave_scale_current + self._wave_breath)

        self._wave_threads: List[_WaveThread] = []
        for index, colour in enumerate(palette):
            base_amp = self._config.amplitude + random.uniform(
                -self._config.amplitude_variation, self._config.amplitude_variation
            )
            speed = random.uniform(self._config.speed_min, self._config.speed_max)
            thread = _WaveThread(
                wave_id=index,
                width=self._width,
                height=self._height,
                base_amplitude=base_amp,
                speed=speed,
                color=colour,
                update_queue=self._update_queue,
                running=self._running,
                scale_getter=_scale_getter,
            )
            thread.start()
            self._wave_threads.append(thread)

        self._process_queue()
        self._update_geometry()

    # ------------------------------------------------------------------
    def destroy(self) -> None:
        self._running.clear()
        if self._process_job is not None:
            try:
                self._window.after_cancel(self._process_job)
            except Exception:
                pass
        self._cancel_animation_jobs()
        try:
            self._window.destroy()
        except Exception:
            pass
        for thread in self._wave_threads:
            if thread.is_alive():
                thread.join(timeout=0.1)

    # ------------------------------------------------------------------
    def on_wake_detected(self) -> None:
        self._listening = True
        self._ensure_visible()
        self._set_wave_target(1.0)
        self._start_breath()
        self._animate(self._config.active_alpha, 0.0, self._config.fade_duration_ms)
        self._schedule_idle(self._config.idle_timeout_ms)

    # ------------------------------------------------------------------
    def set_listening(self, active: bool) -> None:
        self._listening = active
        if active:
            self._ensure_visible()
            self._set_wave_target(0.9)
            self._start_breath()
            self._animate(self._config.active_alpha, 0.0, self._config.fade_duration_ms)
            self._schedule_idle(self._config.idle_timeout_ms)
        else:
            self._stop_breath()
            self._set_wave_target(0.25)
            self._schedule_idle(self._config.idle_timeout_ms)

    # ------------------------------------------------------------------
    def set_speaking(self, active: bool) -> None:
        self._speaking = active
        if active:
            self._ensure_visible()
            self._set_wave_target(1.1)
            self._start_breath()
            self._animate(self._config.active_alpha, 0.0, 240)
        else:
            if not self._listening:
                self._stop_breath()
                self._set_wave_target(0.2)
                self._schedule_idle(self._config.fade_duration_ms + 400)

    # ------------------------------------------------------------------
    def hide_immediately(self) -> None:
        self._listening = False
        self._speaking = False
        self._stop_breath()
        self._set_wave_target(0.0)
        self._animate(0.0, self._slide_offset, 220)
        self._schedule_withdraw(220)

    # ------------------------------------------------------------------
    def _ensure_visible(self) -> None:
        if self._visible:
            return
        self._window.deiconify()
        self._window.lift()
        self._visible = True
        self._current_alpha = 0.0
        self._current_offset = self._slide_offset
        self._window.attributes("-alpha", 0.0)
        self._update_geometry()

    # ------------------------------------------------------------------
    def _process_queue(self) -> None:
        try:
            while True:
                wave_id, coords, colour = self._update_queue.get_nowait()
                if wave_id < len(self._wave_lines):
                    item = self._wave_lines[wave_id]
                    if coords:
                        self._canvas.coords(item, *coords)
                    else:
                        center = self._height / 2
                        self._canvas.coords(item, 0, center, self._width, center)
                    self._canvas.itemconfig(item, fill=colour)
        except queue.Empty:
            pass
        self._process_job = self._window.after(16, self._process_queue)

    # ------------------------------------------------------------------
    def _schedule_idle(self, delay_ms: int) -> None:
        if self._idle_job is not None:
            try:
                self._window.after_cancel(self._idle_job)
            except Exception:
                pass
        self._idle_job = self._window.after(delay_ms, self._fade_out)

    # ------------------------------------------------------------------
    def _fade_out(self) -> None:
        self._idle_job = None
        if self._speaking or self._listening:
            return
        self._stop_breath()
        self._set_wave_target(0.0)
        self._animate(self._config.idle_alpha, self._slide_offset, self._config.fade_duration_ms)
        self._schedule_withdraw(self._config.fade_duration_ms)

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
        self._visible = False
        try:
            self._window.withdraw()
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _animate(self, target_alpha: float, target_offset: float, duration_ms: int) -> None:
        target_alpha = max(0.0, min(1.0, target_alpha))
        steps = max(1, duration_ms // 16)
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
            self._current_alpha = start_alpha + (target_alpha - start_alpha) * eased
            self._current_offset = start_offset + (target_offset - start_offset) * eased
            self._window.attributes("-alpha", max(0.0, min(1.0, self._current_alpha)))
            self._update_geometry()
            if index >= steps:
                self._animation_job = None
            else:
                self._animation_job = self._window.after(16, lambda: _step(index + 1))

        _step(1)

    # ------------------------------------------------------------------
    def _set_wave_target(self, value: float) -> None:
        with self._wave_scale_lock:
            self._wave_scale_target = max(0.0, value)
        if self._scale_job is None:
            self._scale_job = self._window.after(16, self._update_wave_scale)

    # ------------------------------------------------------------------
    def _update_wave_scale(self) -> None:
        with self._wave_scale_lock:
            diff = self._wave_scale_target - self._wave_scale_current
            if abs(diff) < 0.01:
                self._wave_scale_current = self._wave_scale_target
                self._scale_job = None
                return
            self._wave_scale_current += diff * 0.12
        self._scale_job = self._window.after(16, self._update_wave_scale)

    # ------------------------------------------------------------------
    def _start_breath(self) -> None:
        if self._breath_job is not None:
            return

        def _tick() -> None:
            if not (self._listening or self._speaking):
                self._stop_breath()
                return
            with self._wave_scale_lock:
                self._breath_phase = (self._breath_phase + 0.08) % math.tau
                self._wave_breath = 0.08 * math.sin(self._breath_phase)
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
        with self._wave_scale_lock:
            self._wave_breath = 0.0
            self._breath_phase = 0.0

    # ------------------------------------------------------------------
    def _cancel_animation_jobs(self) -> None:
        for job in (self._animation_job, self._fade_job, self._idle_job, self._scale_job, self._breath_job):
            if job is None:
                continue
            try:
                self._window.after_cancel(job)
            except Exception:
                pass
        self._animation_job = None
        self._fade_job = None
        self._idle_job = None
        self._scale_job = None
        self._breath_job = None

    # ------------------------------------------------------------------
    def _update_geometry(self) -> None:
        y_center = int(self._center_y + self._current_offset)
        y_pos = max(0, y_center - (self._height // 2))
        self._window.geometry(f"{self._width}x{self._height}+{self._left}+{y_pos}")

