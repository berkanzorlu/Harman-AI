"""Settings tab for Harman UI."""
from __future__ import annotations

import customtkinter as ctk

from assistant.speech.voices import XTTS_SPEAKERS
from assistant.ui.config_manager import DEFAULT_CONFIG

from .base import BaseTab, NEON_PRIMARY, TEXT_PRIMARY, TEXT_MUTED

THEMES = ["Dark", "Light"]
PALETTES = ["Neon", "Ocean", "Sunset"]


class SettingsTab(BaseTab):
    """Expose global configuration values for the assistant."""

    def __init__(self, master, app: "HarmanDesktopApp") -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=1)

        self.main_frame = self.create_section("Genel Ayarlar", 0, 0)
        self._build_settings()

    # ------------------------------------------------------------------
    def _build_settings(self) -> None:
        settings = self.app.config_manager.get_value("settings", default={})

        row = ctk.CTkFrame(self.main_frame, fg_color="#1f2233", corner_radius=10)
        row.pack(fill="x", padx=12, pady=(0, 12))

        ctk.CTkLabel(row, text="Tema", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).grid(row=0, column=0, padx=16, pady=(12, 4), sticky="w")
        self.theme_option = ctk.CTkOptionMenu(
            row,
            values=THEMES,
            fg_color="#2c3050",
            button_color=NEON_PRIMARY,
            command=self._update_theme,
        )
        self.theme_option.set(settings.get("theme", "Dark"))
        self.theme_option.grid(row=0, column=1, padx=16, pady=(12, 4), sticky="e")

        ctk.CTkLabel(row, text="Renk Paleti", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).grid(row=1, column=0, padx=16, pady=(4, 4), sticky="w")
        self.palette_option = ctk.CTkOptionMenu(
            row,
            values=PALETTES,
            fg_color="#2c3050",
            button_color=NEON_PRIMARY,
            command=self._update_palette,
        )
        self.palette_option.set(settings.get("accent", "Neon"))
        self.palette_option.grid(row=1, column=1, padx=16, pady=(4, 4), sticky="e")

        ctk.CTkLabel(row, text="Ses Hızı", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).grid(row=2, column=0, padx=16, pady=(10, 4), sticky="w")
        self.speed_value = ctk.StringVar(value=f"{settings.get('voice_speed', 1.0):.1f}")
        self.speed_slider = ctk.CTkSlider(
            row,
            from_=0.5,
            to=1.5,
            number_of_steps=20,
            progress_color=NEON_PRIMARY,
            command=self._set_speed,
        )
        self.speed_slider.set(settings.get("voice_speed", 1.0))
        self.speed_slider.grid(row=2, column=1, padx=16, pady=(10, 4), sticky="ew")
        ctk.CTkLabel(row, textvariable=self.speed_value, text_color=TEXT_MUTED, font=("Segoe UI", 12)).grid(row=2, column=2, padx=16, pady=(10, 4))

        ctk.CTkLabel(row, text="Ses Perdesi", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).grid(row=3, column=0, padx=16, pady=(10, 4), sticky="w")
        self.pitch_value = ctk.StringVar(value=f"{settings.get('voice_pitch', 1.0):.1f}")
        self.pitch_slider = ctk.CTkSlider(
            row,
            from_=0.5,
            to=1.5,
            number_of_steps=20,
            progress_color=NEON_PRIMARY,
            command=self._set_pitch,
        )
        self.pitch_slider.set(settings.get("voice_pitch", 1.0))
        self.pitch_slider.grid(row=3, column=1, padx=16, pady=(10, 4), sticky="ew")
        ctk.CTkLabel(row, textvariable=self.pitch_value, text_color=TEXT_MUTED, font=("Segoe UI", 12)).grid(row=3, column=2, padx=16, pady=(10, 4))

        ctk.CTkLabel(row, text="Ses Tonu", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).grid(row=4, column=0, padx=16, pady=(10, 4), sticky="w")
        self.voice_option = ctk.CTkOptionMenu(
            row,
            values=XTTS_SPEAKERS,
            fg_color="#2c3050",
            button_color=NEON_PRIMARY,
            command=self._set_voice_tone,
        )
        self.voice_option.set(settings.get("voice_tone", XTTS_SPEAKERS[0]))
        self.voice_option.grid(row=4, column=1, columnspan=2, padx=16, pady=(10, 4), sticky="ew")

        ctk.CTkLabel(row, text="OpenRouter API Anahtarı", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).grid(row=5, column=0, padx=16, pady=(10, 4), sticky="w")
        self.openrouter_entry = ctk.CTkEntry(row, width=260)
        self.openrouter_entry.insert(0, settings.get("openrouter_api_key", ""))
        self.openrouter_entry.grid(row=5, column=1, columnspan=2, padx=16, pady=(10, 4), sticky="ew")

        ctk.CTkLabel(row, text="TTS Endpoint URL", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).grid(row=6, column=0, padx=16, pady=(10, 4), sticky="w")
        self.tts_entry = ctk.CTkEntry(row, width=260)
        self.tts_entry.insert(0, settings.get("tts_endpoint", ""))
        self.tts_entry.grid(row=6, column=1, columnspan=2, padx=16, pady=(10, 4), sticky="ew")

        ctk.CTkButton(
            row,
            text="Varsayılanlara Dön",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            command=self._reset_defaults,
        ).grid(row=7, column=0, columnspan=3, padx=16, pady=(16, 12), sticky="ew")

        row.grid_columnconfigure(1, weight=1)

    # ------------------------------------------------------------------
    def refresh(self) -> None:  # pragma: no cover - UI updates
        settings = self.app.config_manager.get_value("settings", default={})
        self.theme_option.set(settings.get("theme", "Dark"))
        self.palette_option.set(settings.get("accent", "Neon"))
        self.speed_slider.set(settings.get("voice_speed", 1.0))
        self.speed_value.set(f"{settings.get('voice_speed', 1.0):.1f}")
        self.pitch_slider.set(settings.get("voice_pitch", 1.0))
        self.pitch_value.set(f"{settings.get('voice_pitch', 1.0):.1f}")
        self.voice_option.set(settings.get("voice_tone", XTTS_SPEAKERS[0]))
        self.openrouter_entry.delete(0, "end")
        self.openrouter_entry.insert(0, settings.get("openrouter_api_key", ""))
        self.tts_entry.delete(0, "end")
        self.tts_entry.insert(0, settings.get("tts_endpoint", ""))

    # ------------------------------------------------------------------
    def _update_theme(self, value: str) -> None:
        self.app.config_manager.set_value("settings", "theme", value=value)

    def _update_palette(self, value: str) -> None:
        self.app.config_manager.set_value("settings", "accent", value=value)

    def _set_speed(self, value: float) -> None:
        self.speed_value.set(f"{value:.1f}")
        self.app.config_manager.set_value("settings", "voice_speed", value=float(value))

    def _set_pitch(self, value: float) -> None:
        self.pitch_value.set(f"{value:.1f}")
        self.app.config_manager.set_value("settings", "voice_pitch", value=float(value))

    def _set_voice_tone(self, value: str) -> None:
        self.app.config_manager.set_value("settings", "voice_tone", value=value)

    def _reset_defaults(self) -> None:
        defaults = dict(DEFAULT_CONFIG.get("settings", {}))
        self.app.config_manager.set_value("settings", value=defaults)
        self.refresh()

    def apply_changes(self) -> None:
        self.app.config_manager.set_value("settings", "openrouter_api_key", value=self.openrouter_entry.get().strip())
        self.app.config_manager.set_value("settings", "tts_endpoint", value=self.tts_entry.get().strip())
        self.app.config_manager.set_value("settings", "voice_tone", value=self.voice_option.get())


__all__ = ["SettingsTab"]
