"""Standalone CustomTkinter desktop interface for Harman AI."""
from __future__ import annotations

import subprocess
import sys
import tkinter.messagebox as messagebox
from pathlib import Path
from typing import Dict, List, Optional

import customtkinter as ctk

from assistant.learning import ConversationMemory, KnowledgeStore

from .config_manager import UIConfigManager
from .tabs.base import NEON_PRIMARY
from .tabs.dashboard import DashboardTab
from .tabs.design_studio import DesignStudioTab
from .tabs.features import FeaturesTab
from .tabs.learning_memory import LearningMemoryTab
from .tabs.premium import PremiumTab
from .tabs.settings_tab import SettingsTab
from .tabs.system_controls import SystemControlsTab
from .tabs.web_tools import WebToolsTab

try:  # pragma: no cover - optional runtime helpers
    from assistant.automation import system as system_tools
except Exception:  # pragma: no cover - import guard
    system_tools = None  # type: ignore


class HarmanDesktopApp(ctk.CTk):
    """Main window hosting all management tabs for Harman AI."""

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.title("HARMAN AI — Desktop Assistant")
        self.geometry("1280x780")
        self.minsize(1180, 720)
        self.configure(fg_color=("#0c0f1f", "#050915"))

        self.config_manager = UIConfigManager()
        self.knowledge_store = KnowledgeStore()
        self.conversation_memory = ConversationMemory(self.knowledge_store)

        self._tabs: Dict[str, object] = {}
        self._voice_process: Optional[subprocess.Popen[str]] = None

        self._build_header()
        self._build_tabs()

        self._refresh_job = None
        self._schedule_refresh()

    # ------------------------------------------------------------------
    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="#12152a", corner_radius=0, height=80)
        header.pack(fill="x", side="top")

        logo_frame = ctk.CTkFrame(header, width=60, height=60, fg_color="#1f2240", corner_radius=15)
        logo_frame.pack(side="left", padx=20, pady=12)
        ctk.CTkLabel(logo_frame, text="H", font=("Segoe UI", 28, "bold"), text_color=NEON_PRIMARY).place(relx=0.5, rely=0.5, anchor="center")

        title = ctk.CTkLabel(
            header,
            text="HARMAN AI — Desktop Assistant",
            font=("Segoe UI", 24, "bold"),
            text_color="#f5f6ff",
        )
        title.pack(side="left", padx=10)

        button_row = ctk.CTkFrame(header, fg_color="#12152a")
        button_row.pack(side="right", padx=20)

        ctk.CTkButton(
            button_row,
            text="🎙️ Sesli Asistanı Başlat",
            fg_color=NEON_PRIMARY,
            hover_color="#7c4dff",
            command=self._start_voice_assistant,
        ).pack(side="left", padx=6, pady=16)

        ctk.CTkButton(
            button_row,
            text="🔄 Yeniden Başlat",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            command=self._request_restart,
        ).pack(side="left", padx=6, pady=16)

        ctk.CTkButton(
            button_row,
            text="💾 Ayarları Kaydet",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            command=self.save_settings,
        ).pack(side="left", padx=6, pady=16)

        ctk.CTkButton(
            button_row,
            text="🚪 Kapat",
            fg_color="#2c3050",
            hover_color="#ff4d4f",
            command=self.destroy,
        ).pack(side="left", padx=6, pady=16)

    # ------------------------------------------------------------------
    def _build_tabs(self) -> None:
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        tabview = ctk.CTkTabview(container, segmented_button_fg_color="#1b1f33", segmented_button_selected_color=NEON_PRIMARY)
        tabview.pack(fill="both", expand=True)

        tabs = {
            "Dashboard": DashboardTab,
            "Features": FeaturesTab,
            "Premium": PremiumTab,
            "System Controls": SystemControlsTab,
            "Design Studio": DesignStudioTab,
            "Learning & Memory": LearningMemoryTab,
            "Settings": SettingsTab,
            "Web Tools": WebToolsTab,
        }

        for name, tab_class in tabs.items():
            frame = tabview.add(name)
            frame.grid_columnconfigure(0, weight=1)
            frame.grid_rowconfigure(0, weight=1)
            tab = tab_class(frame, self)
            tab.pack(fill="both", expand=True, padx=4, pady=8)
            self._tabs[name] = tab

    # ------------------------------------------------------------------
    def _schedule_refresh(self) -> None:
        self._refresh_tabs()
        self._refresh_job = self.after(3000, self._schedule_refresh)

    def _refresh_tabs(self) -> None:
        for _name, tab in self._tabs.items():
            if isinstance(tab, SettingsTab):
                continue
            if hasattr(tab, "refresh"):
                try:
                    tab.refresh()  # type: ignore[call-arg]
                except Exception:  # pragma: no cover - defensive UI guard
                    continue

    # ------------------------------------------------------------------
    def get_recent_commands(self, limit: int = 5) -> List[str]:
        entries = self.conversation_memory.recent(limit)
        commands: List[str] = []
        for entry in entries:
            text = entry.user.strip()
            if not text:
                continue
            commands.append(text)
        return list(reversed(commands))

    def get_conversation_history(self, limit: int = 20) -> List[dict]:
        entries = self.conversation_memory.recent(limit)
        return [
            {
                "timestamp": entry.timestamp,
                "user": entry.user,
                "assistant": entry.assistant,
                "success": entry.success,
            }
            for entry in reversed(entries)
        ]

    def clear_conversation_history(self) -> None:
        self.conversation_memory._entries.clear()  # type: ignore[attr-defined]
        self.conversation_memory._save()  # type: ignore[attr-defined]

    # ------------------------------------------------------------------
    def save_settings(self) -> None:
        settings_tab = self._tabs.get("Settings")
        if isinstance(settings_tab, SettingsTab):
            settings_tab.apply_changes()
        self.config_manager.save()
        messagebox.showinfo("Kaydedildi", "Ayarlar başarıyla kaydedildi.")

    def _start_voice_assistant(self) -> None:
        """Launch the Harman voice assistant in a detached subprocess."""

        if self._voice_process and self._voice_process.poll() is None:
            messagebox.showinfo("Sesli Asistan", "Harman sesli modu zaten çalışıyor.")
            return

        python = Path(sys.executable).resolve()
        try:
            self._voice_process = subprocess.Popen(
                [str(python), "-m", "assistant.voice"],
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        except Exception as exc:  # pragma: no cover - runtime guard
            messagebox.showerror("Hata", f"Sesli asistan başlatılamadı: {exc}")
            self._voice_process = None
        else:
            messagebox.showinfo("Sesli Asistan", "Harman sesli modu başlatıldı.")

    def _request_restart(self) -> None:
        if not messagebox.askyesno("Yeniden Başlat", "Sistemi yeniden başlatmak istediğinize emin misiniz?"):
            return
        if system_tools and hasattr(system_tools, "schedule_restart"):
            try:
                system_tools.schedule_restart(60)
                messagebox.showinfo("Planlandı", "Sistem 60 saniye içinde yeniden başlayacak.")
            except Exception as exc:
                messagebox.showerror("Hata", f"Yeniden başlatma planlanamadı: {exc}")
        else:
            messagebox.showwarning("Desteklenmiyor", "Yeniden başlatma yalnızca Windows üzerinde kullanılabilir.")

    # ------------------------------------------------------------------
    def run(self) -> None:
        self.mainloop()


def launch_desktop_ui() -> None:
    """Convenience helper to start the desktop UI."""

    app = HarmanDesktopApp()
    app.run()


__all__ = ["HarmanDesktopApp", "launch_desktop_ui"]


if __name__ == "__main__":
    launch_desktop_ui()
