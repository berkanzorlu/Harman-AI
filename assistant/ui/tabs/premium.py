"""Premium configuration tab for Harman AI."""
from __future__ import annotations

import datetime
import customtkinter as ctk

from .base import BaseTab, NEON_PRIMARY, TEXT_MUTED, TEXT_PRIMARY

PERSONALITY_STATES = ["Ciddi 😐", "Mizahi 😄", "Empatik ❤️"]


class PremiumTab(BaseTab):
    """Expose premium-only levers and diagnostics."""

    def __init__(self, master, app: "HarmanDesktopApp") -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure((0, 1, 2), weight=1)

        self.status_frame = self.create_section("Premium Durumu", 0, 0)
        self.logs_frame = self.create_section("Neural Learning Logs", 1, 0)
        self.actions_frame = self.create_section("Lisans ve Ayarlar", 2, 0)

        self._build_status()
        self._build_logs()
        self._build_actions()

    # ------------------------------------------------------------------
    def _build_status(self) -> None:
        state = self.app.config_manager.get_value("premium", default={})
        self.auto_improve_switch = self.neon_switch(
            self.status_frame,
            "🔥 Auto-Self Improvement",
            self._toggle_auto_improve,
        )
        if state.get("auto_self_improvement", False):
            self.auto_improve_switch.select()
        else:
            self.auto_improve_switch.deselect()
        self.auto_improve_switch.pack(anchor="w", padx=16, pady=(0, 12))

        self.personality_label = ctk.CTkLabel(
            self.status_frame,
            text="Kişilik Modu",
            font=("Segoe UI", 13, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.personality_label.pack(anchor="w", padx=16)

        self.personality_slider = ctk.CTkSlider(
            self.status_frame,
            from_=0,
            to=len(PERSONALITY_STATES) - 1,
            number_of_steps=len(PERSONALITY_STATES) - 1,
            progress_color=NEON_PRIMARY,
            command=self._set_personality,
        )
        self.personality_slider.pack(fill="x", padx=16, pady=(6, 6))
        self.personality_value = ctk.StringVar(value=PERSONALITY_STATES[state.get("adaptive_personality", 1)])
        self.personality_readout = ctk.CTkLabel(
            self.status_frame,
            textvariable=self.personality_value,
            font=("Segoe UI", 12),
            text_color=TEXT_MUTED,
        )
        self.personality_readout.pack(anchor="w", padx=16, pady=(0, 12))
        self.personality_slider.set(state.get("adaptive_personality", 1))

    # ------------------------------------------------------------------
    def _build_logs(self) -> None:
        self.log_list = ctk.CTkScrollableFrame(self.logs_frame, height=180, fg_color="#1f2233", corner_radius=10)
        self.log_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        ctk.CTkLabel(
            self.log_list,
            text="Son otomatik geliştirmeler",
            font=("Segoe UI", 14, "bold"),
            text_color=NEON_PRIMARY,
        ).pack(anchor="w", padx=10, pady=(10, 6))

    # ------------------------------------------------------------------
    def _build_actions(self) -> None:
        state = self.app.config_manager.get_value("premium", default={})
        self.license_status = ctk.CTkLabel(
            self.actions_frame,
            text=self._license_text(state.get("license_active", False)),
            text_color="#4ade80" if state.get("license_active", False) else "#f87171",
            font=("Segoe UI", 13, "bold"),
        )
        self.license_status.pack(anchor="w", padx=16, pady=(0, 12))

        self.license_button = ctk.CTkButton(
            self.actions_frame,
            text="Lisans Anahtarı Gir",
            fg_color=NEON_PRIMARY,
            hover_color="#5f3bd9",
            command=self._prompt_license,
        )
        self.license_button.pack(anchor="w", padx=16, pady=(0, 12))

    # ------------------------------------------------------------------
    def refresh(self) -> None:  # pragma: no cover - UI updates
        state = self.app.config_manager.get_value("premium", default={})
        logs = state.get("neural_logs", []) or []
        for widget in list(self.log_list.winfo_children())[1:]:
            widget.destroy()
        for entry in logs:
            ctk.CTkLabel(
                self.log_list,
                text=f"• {entry}",
                text_color=TEXT_MUTED,
                font=("Segoe UI", 12),
                justify="left",
                anchor="w",
            ).pack(anchor="w", padx=14, pady=4)
        self.license_status.configure(
            text=self._license_text(state.get("license_active", False)),
            text_color="#4ade80" if state.get("license_active", False) else "#f87171",
        )
        self.personality_slider.set(state.get("adaptive_personality", 1))
        self.personality_value.set(PERSONALITY_STATES[state.get("adaptive_personality", 1)])

    # ------------------------------------------------------------------
    def _toggle_auto_improve(self) -> None:
        enabled = bool(self.auto_improve_switch.get())
        self.app.config_manager.set_value("premium", "auto_self_improvement", value=enabled)

    def _set_personality(self, value: float) -> None:
        index = int(round(value))
        index = max(0, min(index, len(PERSONALITY_STATES) - 1))
        self.personality_value.set(PERSONALITY_STATES[index])
        self.app.config_manager.set_value("premium", "adaptive_personality", value=index)

    def _prompt_license(self) -> None:
        dialog = ctk.CTkInputDialog(title="Lisans Anahtarı", text="Premium lisans anahtarınızı girin")
        key = dialog.get_input()
        if key:
            self.app.config_manager.set_value("premium", "license_key", value=key)
            self.app.config_manager.set_value("premium", "license_active", value=True)
            logs = self.app.config_manager.get_value("premium", "neural_logs", default=[])
            logs = list(logs or [])
            logs.insert(0, f"{datetime.datetime.now():%Y-%m-%d %H:%M} Lisans etkinleştirildi")
            self.app.config_manager.set_value("premium", "neural_logs", value=logs[:10])
            self.refresh()

    @staticmethod
    def _license_text(active: bool) -> str:
        return "Premium lisans durumu: Aktif" if active else "Premium lisans durumu: Pasif"


__all__ = ["PremiumTab"]
