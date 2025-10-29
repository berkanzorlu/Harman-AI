"""Animated voice wave canvas for the Harman status popup."""

from __future__ import annotations

import math
from typing import Optional, Sequence

__all__ = ["VoiceWave"]


class VoiceWave:
    """Neon styled sine-wave animation rendered on a Tk canvas."""

    def __init__(
        self,
        tk_module,
        parent,
        *,
        width: int = 240,
        height: int = 60,
        background: str = "#0B132B",
        colors: Sequence[str] = ("#007BFF", "#8A2BE2", "#FF3CAC"),
        bars: int = 6,
    ) -> None:
        self._tk = tk_module
        self._width = width
        self._height = height
        self._colors = tuple(colors)
        self._background = background
        self._phase = 0.0
        self._running = False
        self._after: Optional[str] = None
        self._enabled = True
        self._bars = max(4, bars)

        canvas_bg = background or "#000000"

        self.canvas = tk_module.Canvas(
            parent,
            width=width,
            height=height,
            bg=canvas_bg,
            highlightthickness=0,
            bd=0,
        )

    # ------------------------------------------------------------------
    def pack(self, **kwargs) -> None:
        self.canvas.pack(**kwargs)

    # ------------------------------------------------------------------
    def set_enabled(self, enabled: bool) -> None:
        if enabled == self._enabled:
            return
        self._enabled = enabled
        if not enabled:
            self.stop()
            self.canvas.delete("wave")
            self.canvas.configure(bg=self._background)

    # ------------------------------------------------------------------
    def set_active(self, active: bool) -> None:
        if not self._enabled:
            self.stop()
            return
        if active:
            self.start()
        else:
            self.stop()

    # ------------------------------------------------------------------
    def start(self) -> None:
        if not self._enabled or self._running:
            return
        self._running = True
        self._schedule()

    # ------------------------------------------------------------------
    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._after is not None:
            try:
                self.canvas.after_cancel(self._after)
            except Exception:
                pass
            self._after = None
        self.canvas.delete("wave")

    # ------------------------------------------------------------------
    def destroy(self) -> None:
        self.stop()
        try:
            self.canvas.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _schedule(self) -> None:
        if not self._running:
            return
        self._after = self.canvas.after(33, self._animate)

    # ------------------------------------------------------------------
    def _animate(self) -> None:
        if not self._running:
            return

        self._phase = (self._phase + 0.22) % (2 * math.pi)
        mid_y = self._height / 2
        max_amplitude = self._height * 0.42
        bar_spacing = self._width / (self._bars + 1)
        bar_width = max(12, int(self._width / (self._bars * 2.5)))

        self.canvas.delete("wave")

        for index in range(self._bars):
            fraction = index / max(1, self._bars - 1)
            color = self._gradient_color(fraction)
            phase_offset = self._phase + (fraction * math.pi)
            amplitude = max_amplitude * (0.55 + 0.45 * (0.5 + 0.5 * math.sin(phase_offset)))
            x = bar_spacing * (index + 1)
            y0 = mid_y - amplitude / 2
            y1 = mid_y + amplitude / 2
            self.canvas.create_line(
                x,
                y0,
                x,
                y1,
                fill=color,
                width=bar_width,
                capstyle="round",
                tags="wave",
            )
            self.canvas.create_line(
                x,
                y0,
                x,
                y1,
                fill=color,
                width=bar_width + 8,
                capstyle="round",
                stipple="gray50",
                tags="wave",
            )

        self._schedule()

    # ------------------------------------------------------------------
    def _gradient_color(self, fraction: float) -> str:
        fraction = max(0.0, min(1.0, fraction))
        if len(self._colors) == 1:
            return self._colors[0]
        segment = fraction * (len(self._colors) - 1)
        index = int(segment)
        next_index = min(len(self._colors) - 1, index + 1)
        local_t = segment - index
        start_rgb = self._hex_to_rgb(self._colors[index])
        end_rgb = self._hex_to_rgb(self._colors[next_index])
        blended = tuple(
            int(round(start + (end - start) * local_t)) for start, end in zip(start_rgb, end_rgb)
        )
        return "#%02x%02x%02x" % blended

    # ------------------------------------------------------------------
    @staticmethod
    def _hex_to_rgb(value: str) -> tuple[int, int, int]:
        value = value.lstrip("#")
        if len(value) == 6:
            return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))
        if len(value) == 3:
            return tuple(int(value[i] * 2, 16) for i in range(3))
        return (255, 255, 255)

