"""Feature management tab with toggle controls."""
from __future__ import annotations

import customtkinter as ctk

from .base import BaseTab, TEXT_MUTED


FEATURES = [
    ("🧠 Command Manager", "command_manager"),
    ("📁 File Management", "file_management"),
    ("🪟 Application Control", "application_control"),
    ("🌐 Web Automation", "web_automation"),
    ("🎧 Spotify Integration", "spotify_integration"),
    ("🔈 Media & System Controls", "media_controls"),
    ("🖱️ Mouse & Keyboard Control", "input_control"),
    ("🧩 Visual Design", "visual_design"),
    ("💬 Conversational Memory", "conversational_memory"),
]


class FeaturesTab(BaseTab):
    """Allow the operator to enable/disable Harman capabilities."""

    def __init__(self, master, app: "HarmanDesktopApp") -> None:
        super().__init__(master, app)
        self.grid_columnconfigure((0, 1), weight=1)

        self.switches: dict[str, ctk.CTkSwitch] = {}
        self.status_labels: dict[str, ctk.CTkLabel] = {}

        for index, (label, key) in enumerate(FEATURES):
            column = index % 2
            row = index // 2
            frame = self.create_section(label, row, column)
            frame.grid_columnconfigure(0, weight=1)
            switch = self.neon_switch(frame, "Aktifleştir", lambda k=key: self._toggle_feature(k))
            switch.pack(anchor="w", padx=16, pady=(0, 8))
            status = ctk.CTkLabel(frame, text="", text_color=TEXT_MUTED, font=("Segoe UI", 12))
            status.pack(anchor="w", padx=16, pady=(0, 16))
            self.switches[key] = switch
            self.status_labels[key] = status
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self) -> None:  # pragma: no cover - UI updates
        state = self.app.config_manager.get_value("features", default={}) or {}
        for key, switch in self.switches.items():
            enabled = bool(state.get(key, False))
            if enabled:
                switch.select()
                self.status_labels[key].configure(text="Aktif", text_color="#4ade80")
            else:
                switch.deselect()
                self.status_labels[key].configure(text="Pasif", text_color="#f87171")

    # ------------------------------------------------------------------
    def _toggle_feature(self, key: str) -> None:
        enabled = bool(self.switches[key].get())
        self.app.config_manager.set_value("features", key, value=enabled)
        self.refresh()


__all__ = ["FeaturesTab"]
