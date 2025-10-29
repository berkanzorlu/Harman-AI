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

        self.canvas = tk_module.Canvas(
            parent,
            width=width,
            height=height,
            bg=background,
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

        self._phase = (self._phase + 0.18) % (2 * math.pi)
        mid_y = self._height / 2
        amplitude = self._height * 0.35
        steps = 64

        self.canvas.delete("wave")

        for index, color in enumerate(self._colors):
            offset = self._phase + (index * 0.6)
            width = 6 - (index * 2)
            width = max(2, width)
            coords: list[float] = []
            for step in range(steps + 1):
                fraction = step / steps
                x_pos = fraction * self._width
                y_pos = mid_y + math.sin(offset + (fraction * 2 * math.pi)) * amplitude * (0.9 - index * 0.15)
                coords.extend((x_pos, y_pos))
            self.canvas.create_line(
                *coords,
                fill=color,
                width=width,
                smooth=True,
                splinesteps=24,
                tags="wave",
            )

        # Soft glow effect by drawing a translucent bar (simulated with extra lines).
        glow_coords = [0, mid_y + amplitude * 0.2, self._width, mid_y + amplitude * 0.2]
        self.canvas.create_line(
            *glow_coords,
            fill=self._colors[-1],
            width=8,
            stipple="gray50",
            smooth=True,
            tags="wave",
        )

        self._schedule()

