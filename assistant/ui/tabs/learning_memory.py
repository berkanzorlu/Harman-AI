"""Learning and memory insights tab."""
from __future__ import annotations

import datetime
import customtkinter as ctk

from assistant.learning.knowledge import get_storage_root

from .base import BaseTab, NEON_PRIMARY, TEXT_MUTED, TEXT_PRIMARY


class LearningMemoryTab(BaseTab):
    """Surface conversation history and self-improvement artifacts."""

    def __init__(self, master, app: "HarmanDesktopApp") -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=2)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.conversation_frame = self.create_section("Son Konuşmalar", 0, 0)
        self.stats_frame = self.create_section("Öğrenme Durumu", 0, 1)
        self.logs_frame = self.create_section("Raporlar", 1, 0, 2)

        self.grid_rowconfigure(1, weight=1)

        self._build_conversation_panel()
        self._build_stats_panel()
        self._build_logs_panel()
        self.refresh()

    # ------------------------------------------------------------------
    def _build_conversation_panel(self) -> None:
        toolbar = ctk.CTkFrame(self.conversation_frame, fg_color="#1f2233", corner_radius=10)
        toolbar.pack(fill="x", padx=12, pady=(0, 12))

        ctk.CTkButton(
            toolbar,
            text="Hafızayı Temizle",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            command=self._clear_memory,
        ).pack(side="left", padx=8, pady=12)

        self.conversation_list = ctk.CTkScrollableFrame(self.conversation_frame, fg_color="#1f2233", corner_radius=10)
        self.conversation_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    # ------------------------------------------------------------------
    def _build_stats_panel(self) -> None:
        self.learned_label = ctk.CTkLabel(
            self.stats_frame,
            text="Öğrenilen komut sayısı: 0",
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 14, "bold"),
        )
        self.learned_label.pack(anchor="w", padx=16, pady=(12, 8))

    # ------------------------------------------------------------------
    def _build_logs_panel(self) -> None:
        self.report_box = ctk.CTkTextbox(self.logs_frame, fg_color="#0e101d", text_color="#e8edff", height=200)
        self.report_box.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.report_box.configure(state="disabled")

        ctk.CTkButton(
            self.logs_frame,
            text="Raporları Dışa Aktar",
            fg_color=NEON_PRIMARY,
            hover_color="#5f3bd9",
            command=self._export_reports,
        ).pack(anchor="e", padx=16, pady=(0, 12))

    # ------------------------------------------------------------------
    def refresh(self) -> None:  # pragma: no cover - UI updates
        self._render_conversations()
        learned = self.app.config_manager.get_value("learning", "learned_command_count", default=0)
        self.learned_label.configure(text=f"Öğrenilen komut sayısı: {learned}")
        self._render_reports()

    def _render_conversations(self) -> None:
        for widget in self.conversation_list.winfo_children():
            widget.destroy()
        conversations = self.app.get_conversation_history(limit=20)
        if not conversations:
            ctk.CTkLabel(
                self.conversation_list,
                text="Henüz konuşma kaydı yok.",
                text_color=TEXT_MUTED,
                font=("Segoe UI", 12),
            ).pack(anchor="w", padx=12, pady=8)
            return
        for entry in conversations:
            timestamp = datetime.datetime.fromtimestamp(entry["timestamp"]).strftime("%Y-%m-%d %H:%M")
            success = "✅" if entry.get("success", True) else "⚠️"
            bubble = ctk.CTkFrame(self.conversation_list, fg_color="#202337", corner_radius=10)
            bubble.pack(fill="x", padx=12, pady=6)
            ctk.CTkLabel(
                bubble,
                text=f"{timestamp} {success}",
                text_color=TEXT_PRIMARY,
                font=("Segoe UI", 12, "bold"),
            ).pack(anchor="w", padx=10, pady=(8, 0))
            ctk.CTkLabel(
                bubble,
                text=f"Sen: {entry['user']}",
                text_color=TEXT_MUTED,
                font=("Segoe UI", 12),
                wraplength=380,
                justify="left",
            ).pack(anchor="w", padx=10, pady=(4, 0))
            ctk.CTkLabel(
                bubble,
                text=f"Harman: {entry['assistant']}",
                text_color=TEXT_MUTED,
                font=("Segoe UI", 12),
                wraplength=380,
                justify="left",
            ).pack(anchor="w", padx=10, pady=(0, 8))

    def _render_reports(self) -> None:
        storage = get_storage_root()
        diagnostics = storage / "self_diagnostics_report.txt"
        updates = storage / "self_update_log.txt"
        lines: list[str] = []
        if diagnostics.exists():
            lines.append("=== Self Diagnostics ===")
            lines.append(diagnostics.read_text(encoding="utf-8"))
        if updates.exists():
            lines.append("=== Self Update Log ===")
            lines.append(updates.read_text(encoding="utf-8"))
        text = "\n\n".join(lines) if lines else "Henüz rapor bulunamadı."
        self.report_box.configure(state="normal")
        self.report_box.delete("1.0", "end")
        self.report_box.insert("end", text)
        self.report_box.configure(state="disabled")

    # ------------------------------------------------------------------
    def _clear_memory(self) -> None:
        self.app.clear_conversation_history()
        self.refresh()

    def _export_reports(self) -> None:
        storage = get_storage_root()
        export_dir = storage / "reports"
        export_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        export_path = export_dir / f"learning_export_{timestamp}.txt"
        export_path.write_text(self.report_box.get("1.0", "end").strip(), encoding="utf-8")
        self.app.config_manager.append_unique(("learning", "exports"), str(export_path), limit=10)
        self.report_box.configure(state="normal")
        self.report_box.insert("end", f"\n\nRapor dışa aktarıldı: {export_path}")
        self.report_box.configure(state="disabled")


__all__ = ["LearningMemoryTab"]
