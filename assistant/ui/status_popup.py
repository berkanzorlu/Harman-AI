"""Lightweight status popup for Harman's voice assistant."""

from __future__ import annotations

import queue
import threading
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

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
        try:
            import tkinter as tk
        except Exception as exc:  # pragma: no cover - Tk may be unavailable during tests
            raise StatusPopupUnavailable("Tkinter kullanılamadı") from exc

        self._tk = tk
        self._title = title
        self._width = width
        self._height = height
        self._margin = margin
        self._queue: "queue.Queue[Tuple[str, Optional[str], Optional[str]]]" = queue.Queue()
        self._stop_event = threading.Event()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="StatusPopupThread", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=3.0):
            raise StatusPopupUnavailable("Durum penceresi başlatılamadı")

    # Public API -----------------------------------------------------

    def show(self, message: str, *, tone: str = "default") -> None:
        """Display ``message`` using the given tone."""

        if not message:
            self.hide()
            return
        self._queue.put(("show", message, tone))

    def hide(self) -> None:
        """Hide the popup window."""

        self._queue.put(("hide", None, None))

    def stop(self) -> None:
        """Stop the popup thread and close the window."""

        self._queue.put(("stop", None, None))
        self._stop_event.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    # Internal helpers ------------------------------------------------

    def _run(self) -> None:  # pragma: no cover - UI thread not unit-tested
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

        frame = tk.Frame(root, bg=self._STYLES["default"].background, padx=18, pady=14, bd=0, highlightthickness=0)
        frame.pack(fill="both", expand=True)

        circle_canvas = tk.Canvas(frame, width=22, height=22, highlightthickness=0, bg=self._STYLES["default"].background)
        circle_canvas.pack(anchor="w", pady=(0, 6))
        circle_canvas.create_oval(3, 3, 19, 19, fill=self._STYLES["default"].circle, outline="")

        title_label = tk.Label(
            frame,
            text=self._title,
            font=("Segoe UI", 14, "bold"),
            fg=self._STYLES["default"].accent,
            bg=self._STYLES["default"].background,
        )
        title_label.pack(anchor="w")

        subtitle = tk.Label(
            frame,
            text="Harman sizi dinliyor...",
            font=("Segoe UI", 11),
            fg=self._STYLES["default"].foreground,
            bg=self._STYLES["default"].background,
            wraplength=self._width - 48,
            justify="left",
        )
        subtitle.pack(anchor="w", pady=(4, 0))

        self._frame = frame
        self._root = root
        self._title_label = title_label
        self._subtitle = subtitle
        self._circle = circle_canvas
        self._visible = False

        self._ready.set()

        def _poll_queue() -> None:
            while True:
                try:
                    action, payload, tone = self._queue.get_nowait()
                except queue.Empty:
                    break
                if action == "stop":
                    root.after(0, root.destroy)
                    return
                if action == "hide":
                    root.withdraw()
                    self._visible = False
                    continue
                if action == "show" and payload:
                    self._apply_style(tone or "default")
                    self._subtitle.configure(text=payload)
                    if not self._visible:
                        self._show_window()
                    else:
                        root.deiconify()
                        root.lift()
            if not self._stop_event.is_set():
                root.after(120, _poll_queue)

        _poll_queue()
        root.mainloop()

    def _apply_style(self, tone: str) -> None:
        style = self._STYLES.get(tone, self._STYLES["default"])
        self._frame.configure(bg=style.background)
        self._subtitle.configure(bg=style.background, fg=style.foreground)
        self._title_label.configure(bg=style.background, fg=style.accent)
        self._circle.configure(bg=style.background)
        self._circle.delete("all")
        self._circle.create_oval(3, 3, 19, 19, fill=style.circle, outline="")
        self._root.configure(bg=style.border)

    def _show_window(self) -> None:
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

    def __del__(self) -> None:  # pragma: no cover - best-effort cleanup
        try:
            self.stop()
        except Exception:
            pass
