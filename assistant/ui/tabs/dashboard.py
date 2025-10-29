"""Dashboard tab providing realtime status information."""
from __future__ import annotations

import psutil
import customtkinter as ctk

from .base import BaseTab, NEON_PRIMARY, TEXT_PRIMARY, TEXT_MUTED


class DashboardTab(BaseTab):
    """Overview of the assistant state and live metrics."""

    def __init__(self, master, app: "HarmanDesktopApp") -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.status_frame = self.create_section("Asistan Durumu", 0, 0)
        self.metrics_frame = self.create_section("Sistem Kaynakları", 0, 1)
        self.controls_frame = self.create_section("Denetimler", 1, 0, 2)

        self._build_status()
        self._build_metrics()
        self._build_controls()

        self._last_commands: list[str] = []

    # ------------------------------------------------------------------
    def _build_status(self) -> None:
        state = self.app.config_manager.get_value("assistant_state", default={})
        status_text = "Aktif" if state.get("active", True) else "Pasif"
        status_color = "#3ddc84" if state.get("active", True) else "#ff4d4f"

        self.status_badge = ctk.CTkFrame(
            self.status_frame,
            fg_color=status_color,
            corner_radius=999,
            width=12,
            height=12,
        )
        self.status_badge.place(relx=0.02, rely=0.2, relheight=0.6)

        self.status_label = ctk.CTkLabel(
            self.status_frame,
            text=f"Harman şu an {status_text}",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.status_label.pack(anchor="w", padx=20, pady=(6, 12))

        self.command_list = ctk.CTkScrollableFrame(self.status_frame, height=180, corner_radius=10, fg_color="#1f2233")
        self.command_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        ctk.CTkLabel(
            self.command_list,
            text="Son 5 komut",
            font=("Segoe UI", 14, "bold"),
            text_color=NEON_PRIMARY,
        ).pack(anchor="w", padx=10, pady=(10, 6))

    # ------------------------------------------------------------------
    def _build_metrics(self) -> None:
        self.cpu_var = ctk.StringVar(value="CPU: 0%")
        self.ram_var = ctk.StringVar(value="RAM: 0%")
        self.disk_var = ctk.StringVar(value="Disk: 0%")

        self.cpu_bar = self._build_metric_row(self.metrics_frame, "CPU", self.cpu_var, 0)
        self.ram_bar = self._build_metric_row(self.metrics_frame, "RAM", self.ram_var, 1)
        self.disk_bar = self._build_metric_row(self.metrics_frame, "Disk", self.disk_var, 2)

    # ------------------------------------------------------------------
    def _build_metric_row(self, master, label: str, text_var: ctk.StringVar, row: int):
        frame = ctk.CTkFrame(master, fg_color="#1f2233", corner_radius=10)
        frame.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(frame, text=label, font=("Segoe UI", 14, "bold"), text_color=TEXT_PRIMARY).pack(
            anchor="w", padx=12, pady=(10, 4)
        )
        bar = ctk.CTkProgressBar(frame, determinate_speed=1.5, corner_radius=8, height=16, progress_color=NEON_PRIMARY)
        bar.pack(fill="x", padx=12, pady=(0, 8))
        bar.set(0)
        ctk.CTkLabel(frame, textvariable=text_var, font=("Segoe UI", 12), text_color=TEXT_MUTED).pack(
            anchor="w", padx=12, pady=(0, 10)
        )
        return bar

    # ------------------------------------------------------------------
    def _build_controls(self) -> None:
        toggles = ctk.CTkFrame(self.controls_frame, fg_color="#1f2233", corner_radius=10)
        toggles.pack(fill="x", padx=12, pady=(0, 12))

        listening_state = self.app.config_manager.get_value("assistant_state", "listening_mode", default=True)
        learning_state = self.app.config_manager.get_value("assistant_state", "auto_learning", default=True)

        self.listening_switch = self.neon_switch(toggles, "Dinleme Modu", self._toggle_listening)
        self.listening_switch.pack(side="left", padx=12, pady=16)
        self.listening_switch.select() if listening_state else self.listening_switch.deselect()

        self.learning_switch = self.neon_switch(toggles, "Oto Öğrenme Motoru", self._toggle_learning)
        self.learning_switch.pack(side="left", padx=12, pady=16)
        self.learning_switch.select() if learning_state else self.learning_switch.deselect()

        status_frame = ctk.CTkFrame(self.controls_frame, fg_color="#1f2233", corner_radius=10)
        status_frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        mic_ready = self.app.config_manager.get_value("assistant_state", "microphone_ready", default=True)
        spk_ready = self.app.config_manager.get_value("assistant_state", "speaker_ready", default=True)

        self.mic_label = ctk.CTkLabel(
            status_frame,
            text=f"Mikrofon: {'Hazır' if mic_ready else 'Pasif'}",
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 13),
        )
        self.mic_label.pack(anchor="w", padx=12, pady=(12, 6))

        self.spk_label = ctk.CTkLabel(
            status_frame,
            text=f"Hoparlör: {'Hazır' if spk_ready else 'Pasif'}",
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 13),
        )
        self.spk_label.pack(anchor="w", padx=12, pady=(0, 12))

    # ------------------------------------------------------------------
    def refresh(self) -> None:  # pragma: no cover - UI updates
        state = self.app.config_manager.get_value("assistant_state", default={})
        status_text = "Aktif" if state.get("active", True) else "Pasif"
        self.status_label.configure(text=f"Harman şu an {status_text}")
        status_color = "#3ddc84" if state.get("active", True) else "#ff4d4f"
        self.status_badge.configure(fg_color=status_color)

        mic_ready = state.get("microphone_ready", True)
        spk_ready = state.get("speaker_ready", True)
        self.mic_label.configure(text=f"Mikrofon: {'Hazır' if mic_ready else 'Pasif'}")
        self.spk_label.configure(text=f"Hoparlör: {'Hazır' if spk_ready else 'Pasif'}")

        self._update_metrics()
        self._update_recent_commands()

    # ------------------------------------------------------------------
    def _update_metrics(self) -> None:
        try:
            cpu = psutil.cpu_percent(interval=None)
            memory = psutil.virtual_memory().percent
            partitions = psutil.disk_partitions()
            mount = partitions[0].mountpoint if partitions else "/"
            disk = psutil.disk_usage(mount).percent
        except Exception:
            cpu = memory = disk = 0
        self.cpu_bar.set(cpu / 100)
        self.ram_bar.set(memory / 100)
        self.disk_bar.set(disk / 100)
        self.cpu_var.set(f"CPU: {cpu:.0f}%")
        self.ram_var.set(f"RAM: {memory:.0f}%")
        self.disk_var.set(f"Disk: {disk:.0f}%")

    # ------------------------------------------------------------------
    def _update_recent_commands(self) -> None:
        commands = self.app.get_recent_commands()
        if commands == self._last_commands:
            return
        for widget in list(self.command_list.winfo_children())[1:]:
            widget.destroy()
        for cmd in commands:
            ctk.CTkLabel(
                self.command_list,
                text=f"• {cmd}",
                anchor="w",
                justify="left",
                text_color=TEXT_MUTED,
                font=("Segoe UI", 12),
            ).pack(anchor="w", padx=14, pady=4)
        self._last_commands = commands

    # ------------------------------------------------------------------
    def _toggle_listening(self) -> None:
        enabled = bool(self.listening_switch.get())
        self.app.config_manager.set_value("assistant_state", "listening_mode", value=enabled)

    def _toggle_learning(self) -> None:
        enabled = bool(self.learning_switch.get())
        self.app.config_manager.set_value("assistant_state", "auto_learning", value=enabled)


__all__ = ["DashboardTab"]
