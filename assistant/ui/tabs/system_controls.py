"""System control utilities tab."""
from __future__ import annotations

import customtkinter as ctk

from .base import BaseTab, NEON_PRIMARY, TEXT_PRIMARY, TEXT_MUTED

try:  # pragma: no cover - optional at runtime
    from assistant.automation import system as system_tools
except Exception:  # pragma: no cover - import guard
    system_tools = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from assistant.modules.ai_extensions import screen_brightness as brightness
except Exception:  # pragma: no cover - import guard
    brightness = None  # type: ignore


class SystemControlsTab(BaseTab):
    """Manual system operations triggered from the UI."""

    def __init__(self, master, app: "HarmanDesktopApp") -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure((0, 1, 2), weight=1)

        self.audio_frame = self.create_section("Ses & Parlaklık", 0, 0)
        self.schedule_frame = self.create_section("Zamanlayıcılar & Güvenlik", 1, 0)
        self.powershell_frame = self.create_section("PowerShell", 2, 0)

        self._volume_job = None
        self._brightness_job = None

        self._build_audio_controls()
        self._build_schedule_controls()
        self._build_powershell_console()

    # ------------------------------------------------------------------
    def _build_audio_controls(self) -> None:
        state = self.app.config_manager.get_value("system_controls", default={})

        volume_row = ctk.CTkFrame(self.audio_frame, fg_color="#1f2233", corner_radius=10)
        volume_row.pack(fill="x", padx=12, pady=(0, 12))
        ctk.CTkLabel(volume_row, text="🔊 Ses Seviyesi", font=("Segoe UI", 14, "bold"), text_color=TEXT_PRIMARY).pack(
            anchor="w", padx=16, pady=(12, 4)
        )
        self.volume_value = ctk.StringVar(value=f"{state.get('volume', 50)}%")
        self.volume_slider = ctk.CTkSlider(
            volume_row,
            from_=0,
            to=100,
            number_of_steps=100,
            progress_color=NEON_PRIMARY,
            command=self._queue_volume,
        )
        self.volume_slider.pack(fill="x", padx=16, pady=(0, 6))
        self.volume_slider.set(state.get("volume", 50))
        ctk.CTkLabel(volume_row, textvariable=self.volume_value, text_color=TEXT_MUTED, font=("Segoe UI", 12)).pack(
            anchor="w", padx=16, pady=(0, 12)
        )

        brightness_row = ctk.CTkFrame(self.audio_frame, fg_color="#1f2233", corner_radius=10)
        brightness_row.pack(fill="x", padx=12, pady=(0, 12))
        ctk.CTkLabel(
            brightness_row,
            text="🖥️ Parlaklık",
            font=("Segoe UI", 14, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=16, pady=(12, 4))
        self.brightness_value = ctk.StringVar(value=f"{state.get('brightness', 50)}%")
        self.brightness_slider = ctk.CTkSlider(
            brightness_row,
            from_=0,
            to=100,
            number_of_steps=100,
            progress_color=NEON_PRIMARY,
            command=self._queue_brightness,
        )
        self.brightness_slider.pack(fill="x", padx=16, pady=(0, 6))
        self.brightness_slider.set(state.get("brightness", 50))
        ctk.CTkLabel(
            brightness_row,
            textvariable=self.brightness_value,
            text_color=TEXT_MUTED,
            font=("Segoe UI", 12),
        ).pack(anchor="w", padx=16, pady=(0, 12))

    # ------------------------------------------------------------------
    def _build_schedule_controls(self) -> None:
        state = self.app.config_manager.get_value("system_controls", default={})

        controls = ctk.CTkFrame(self.schedule_frame, fg_color="#1f2233", corner_radius=10)
        controls.pack(fill="x", padx=12, pady=(0, 12))

        option_values = ["1", "5", "10", "30", "60"]
        self.restart_choice = ctk.StringVar(value=str(state.get("restart_delay_minutes", 5)))

        ctk.CTkLabel(
            controls,
            text="⏰ Yeniden başlatma zamanlayıcısı (dakika)",
            font=("Segoe UI", 13, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=16, pady=(12, 4))

        self.restart_menu = ctk.CTkOptionMenu(
            controls,
            values=option_values,
            variable=self.restart_choice,
            fg_color="#2c3050",
            button_color=NEON_PRIMARY,
        )
        self.restart_menu.pack(anchor="w", padx=16, pady=(0, 8))

        button_row = ctk.CTkFrame(controls, fg_color="#1f2233")
        button_row.pack(fill="x", padx=12, pady=(4, 12))

        ctk.CTkButton(
            button_row,
            text="Zamanlayıcıyı Ayarla",
            fg_color=NEON_PRIMARY,
            hover_color="#5f3bd9",
            command=self._schedule_restart,
        ).pack(side="left", padx=6, pady=6)

        ctk.CTkButton(
            button_row,
            text="💾 Disk temizleme",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            command=self._disk_cleanup,
        ).pack(side="left", padx=6, pady=6)

        ctk.CTkButton(
            button_row,
            text="🔒 Ekranı kilitle",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            command=self._lock_screen,
        ).pack(side="left", padx=6, pady=6)

    # ------------------------------------------------------------------
    def _build_powershell_console(self) -> None:
        state = self.app.config_manager.get_value("system_controls", "powershell_history", default=[])

        entry_row = ctk.CTkFrame(self.powershell_frame, fg_color="#1f2233", corner_radius=10)
        entry_row.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.powershell_entry = ctk.CTkEntry(entry_row, placeholder_text="PowerShell komutu", font=("Segoe UI", 12))
        self.powershell_entry.pack(fill="x", padx=16, pady=(12, 8))

        ctk.CTkButton(
            entry_row,
            text="Çalıştır",
            fg_color=NEON_PRIMARY,
            hover_color="#5f3bd9",
            command=self._run_powershell,
        ).pack(anchor="e", padx=16, pady=(0, 8))

        self.powershell_output = ctk.CTkTextbox(entry_row, height=140, fg_color="#0e101d", text_color="#e8edff")
        self.powershell_output.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.powershell_output.configure(state="normal")
        self._render_history(state)
        self.powershell_output.configure(state="disabled")

    # ------------------------------------------------------------------
    def _queue_volume(self, value: float) -> None:
        self.volume_value.set(f"{int(value)}%")
        self.app.config_manager.set_value("system_controls", "volume", value=int(value))
        if self._volume_job:
            self.after_cancel(self._volume_job)
        self._volume_job = self.after(300, self._apply_volume)

    def _apply_volume(self) -> None:
        self._volume_job = None
        level = self.app.config_manager.get_value("system_controls", "volume", default=50)
        if system_tools and hasattr(system_tools, "set_system_volume"):
            try:
                system_tools.set_system_volume(level)
            except Exception as exc:  # pragma: no cover - runtime guard
                self._append_output(f"Ses ayarlanamadı: {exc}")

    def _queue_brightness(self, value: float) -> None:
        self.brightness_value.set(f"{int(value)}%")
        self.app.config_manager.set_value("system_controls", "brightness", value=int(value))
        if self._brightness_job:
            self.after_cancel(self._brightness_job)
        self._brightness_job = self.after(300, self._apply_brightness)

    def _apply_brightness(self) -> None:
        self._brightness_job = None
        level = self.app.config_manager.get_value("system_controls", "brightness", default=50)
        if brightness and hasattr(brightness, "set_brightness"):
            try:
                brightness.set_brightness(int(level))
            except Exception as exc:  # pragma: no cover
                self._append_output(f"Parlaklık ayarlanamadı: {exc}")

    # ------------------------------------------------------------------
    def _schedule_restart(self) -> None:
        minutes = int(self.restart_choice.get())
        self.app.config_manager.set_value("system_controls", "restart_delay_minutes", value=minutes)
        if system_tools and hasattr(system_tools, "schedule_restart"):
            try:
                system_tools.schedule_restart(minutes * 60)
                self._append_output(f"{minutes} dakika sonra yeniden başlatma planlandı.")
            except Exception as exc:  # pragma: no cover
                self._append_output(f"Zamanlayıcı ayarlanamadı: {exc}")

    def _disk_cleanup(self) -> None:
        if system_tools and hasattr(system_tools, "run_powershell"):
            try:
                system_tools.run_powershell("Start-Process cleanmgr -ArgumentList '/sagerun:1'", wait=False)
                self._append_output("Disk temizleme aracı başlatıldı.")
            except Exception as exc:  # pragma: no cover
                self._append_output(f"Disk temizleme çalıştırılamadı: {exc}")

    def _lock_screen(self) -> None:
        if system_tools and hasattr(system_tools, "run_powershell"):
            try:
                system_tools.run_powershell("rundll32.exe user32.dll,LockWorkStation", wait=False)
                self._append_output("Ekran kilitleniyor.")
            except Exception as exc:  # pragma: no cover
                self._append_output(f"Ekran kilitlenemedi: {exc}")

    def _run_powershell(self) -> None:
        command = self.powershell_entry.get().strip()
        if not command:
            return
        if system_tools and hasattr(system_tools, "run_powershell"):
            try:
                output = system_tools.run_powershell(command, wait=True)
            except Exception as exc:  # pragma: no cover
                output = f"Komut çalıştırılamadı: {exc}"
        else:
            output = "Bu özellik yalnızca Windows üzerinde kullanılabilir."
        self.app.config_manager.append_unique(("system_controls", "powershell_history"), command, limit=10)
        self._append_output(f"> {command}\n{output}\n")

    # ------------------------------------------------------------------
    def _append_output(self, text: str) -> None:
        self.powershell_output.configure(state="normal")
        self.powershell_output.insert("end", text + "\n")
        self.powershell_output.see("end")
        self.powershell_output.configure(state="disabled")

    def _render_history(self, history) -> None:
        if not history:
            return
        for command in history:
            self._append_output(f"> {command}\n")


__all__ = ["SystemControlsTab"]
