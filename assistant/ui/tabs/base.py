"""Base classes and styling helpers for the CustomTkinter UI."""
from __future__ import annotations

import customtkinter as ctk


NEON_PRIMARY = "#7f5af0"
NEON_SECONDARY = "#2cb1ff"
CARD_BG = "#1b1d2d"
CARD_FG = "#141625"
TEXT_PRIMARY = "#f5f6ff"
TEXT_MUTED = "#97a0c3"


class BaseTab(ctk.CTkFrame):
    """Common base for all tabs, providing consistent styling."""

    def __init__(self, master, app: "HarmanDesktopApp", **kwargs):
        super().__init__(master, fg_color=CARD_BG, corner_radius=15, **kwargs)
        self.app = app
        self.configure(border_width=1, border_color="#2a2d3e")

    # ------------------------------------------------------------------
    def create_section(self, title: str, row: int, column: int = 0, columnspan: int = 1):
        frame = ctk.CTkFrame(self, fg_color=CARD_FG, corner_radius=12, border_width=1, border_color="#2a2d3e")
        frame.grid(row=row, column=column, columnspan=columnspan, padx=12, pady=12, sticky="nsew")
        label = ctk.CTkLabel(frame, text=title, font=("Segoe UI", 16, "bold"), text_color=TEXT_PRIMARY)
        label.pack(anchor="w", padx=12, pady=(12, 6))
        return frame

    # ------------------------------------------------------------------
    def neon_switch(self, master, text: str, command):
        return ctk.CTkSwitch(
            master,
            text=text,
            fg_color="#3a3f58",
            progress_color=NEON_PRIMARY,
            button_color=NEON_SECONDARY,
            button_hover_color=NEON_PRIMARY,
            font=("Segoe UI", 13),
            text_color=TEXT_PRIMARY,
            command=command,
        )

    # ------------------------------------------------------------------
    def refresh(self) -> None:  # pragma: no cover - UI hooks
        """Optional hook for periodic refreshes."""
        return


__all__ = [
    "BaseTab",
    "NEON_PRIMARY",
    "NEON_SECONDARY",
    "CARD_BG",
    "CARD_FG",
    "TEXT_PRIMARY",
    "TEXT_MUTED",
]
