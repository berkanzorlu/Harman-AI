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


class StatusPopup:
    """Small Tkinter overlay that displays assistant status."""

    _STYLES: Dict[str, _Style] = {
        "default": _Style("#111827", "#F9FAFB", "#60A5FA", "#1F2937"),
        "boot": _Style("#111827", "#E5E7EB", "#34D399", "#1F2937"),
        "listening": _Style("#0F172A", "#F8FAFC", "#38BDF8", "#1E293B"),
        "thinking": _Style("#1F2937", "#E5E7EB", "#C084FC", "#111827"),
        "research": _Style("#1E1B4B", "#E0E7FF", "#6366F1", "#0F172A"),
        "working": _Style("#1A2E05", "#F0FDF4", "#4ADE80", "#14532D"),
        "waiting": _Style("#312E81", "#E0E7FF", "#C7D2FE", "#1E1B4B"),
        "speaking": _Style("#1E293B", "#E2E8F0", "#FBBF24", "#0F172A"),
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
        root.configure(bg=self._STYLES["default"].border)
        root.title(self._title)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", lambda: None)

        frame = tk.Frame(root, bg=self._STYLES["default"].background, padx=14, pady=10)
        frame.pack(fill="both", expand=True)

        title_label = tk.Label(
            frame,
            text=self._title,
            font=("Segoe UI", 11, "bold"),
            fg=self._STYLES["default"].accent,
            bg=self._STYLES["default"].background,
        )
        title_label.pack(anchor="w")

        self._status_label = tk.Label(
            frame,
            text="",
            justify="left",
            font=("Segoe UI", 11),
            fg=self._STYLES["default"].foreground,
            bg=self._STYLES["default"].background,
            wraplength=self._width - 40,
        )
        self._status_label.pack(anchor="w", pady=(6, 0))

        self._frame = frame
        self._root = root
        self._title_label = title_label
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
                    self._status_label.configure(text=payload)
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
        self._status_label.configure(bg=style.background, fg=style.foreground)
        self._title_label.configure(bg=style.background, fg=style.accent)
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
