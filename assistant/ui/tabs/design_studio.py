"""Design studio tab to drive OpenRouter powered logo creation."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

import customtkinter as ctk
from PIL import Image

from assistant.automation.design import DesignServiceUnavailable, generate_logo
from assistant.learning.knowledge import get_storage_root

from .base import BaseTab, NEON_PRIMARY, TEXT_PRIMARY, TEXT_MUTED


class DesignStudioTab(BaseTab):
    """Allow users to trigger logo generation and manage history."""

    def __init__(self, master, app: "HarmanDesktopApp") -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=2)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.main_frame = self.create_section("Logo Tasarımı", 0, 0)
        self.history_frame = self.create_section("Geçmiş Tasarımlar", 0, 1)

        self._preview_image: Optional[ctk.CTkImage] = None
        self._preview_path: Optional[Path] = None

        self._build_main_area()
        self._build_history()
        self.refresh()

    # ------------------------------------------------------------------
    def _build_main_area(self) -> None:
        self.description_box = ctk.CTkTextbox(self.main_frame, height=120, fg_color="#1f2233", text_color=TEXT_PRIMARY)
        self.description_box.pack(fill="x", padx=12, pady=(0, 12))
        self.description_box.insert("end", "Logo konseptini buraya yazın...")

        button_row = ctk.CTkFrame(self.main_frame, fg_color="#1f2233", corner_radius=10)
        button_row.pack(fill="x", padx=12, pady=(0, 12))

        self.generate_button = ctk.CTkButton(
            button_row,
            text="Üret",
            fg_color=NEON_PRIMARY,
            hover_color="#5f3bd9",
            command=self._on_generate,
        )
        self.generate_button.pack(side="left", padx=8, pady=12)

        self.save_button = ctk.CTkButton(
            button_row,
            text="Kaydet",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            state="disabled",
            command=self._save_preview,
        )
        self.save_button.pack(side="left", padx=8, pady=12)

        self.status_label = ctk.CTkLabel(button_row, text="", text_color=TEXT_MUTED, font=("Segoe UI", 12))
        self.status_label.pack(side="left", padx=8)

        self.preview_panel = ctk.CTkLabel(self.main_frame, text="Önizleme henüz yok", text_color=TEXT_MUTED)
        self.preview_panel.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    # ------------------------------------------------------------------
    def _build_history(self) -> None:
        self.history_list = ctk.CTkScrollableFrame(self.history_frame, fg_color="#1f2233", corner_radius=10)
        self.history_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        ctk.CTkLabel(
            self.history_list,
            text="Son tasarımlar",
            text_color=NEON_PRIMARY,
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", padx=10, pady=(10, 6))

    # ------------------------------------------------------------------
    def refresh(self) -> None:  # pragma: no cover - UI updates
        history = self.app.config_manager.get_value("design", "history", default=[]) or []
        for widget in list(self.history_list.winfo_children())[1:]:
            widget.destroy()
        for path in history:
            item = ctk.CTkButton(
                self.history_list,
                text=Path(path).name,
                anchor="w",
                fg_color="#2c3050",
                hover_color="#5f3bd9",
                command=lambda p=path: self._load_preview(Path(p)),
            )
            item.pack(fill="x", padx=12, pady=4)

        preview = self.app.config_manager.get_value("design", "last_preview", default="")
        if preview:
            candidate = Path(preview)
            if candidate.exists():
                self._load_preview(candidate)

    # ------------------------------------------------------------------
    def _on_generate(self) -> None:
        description = self.description_box.get("1.0", "end").strip()
        if not description or description == "Logo konseptini buraya yazın...":
            self.status_label.configure(text="Lütfen logo açıklaması girin.")
            return

        self.status_label.configure(text="OpenRouter ile tasarlanıyor...")
        self.generate_button.configure(state="disabled")

        def _worker() -> None:
            try:
                output_path = generate_logo(description)
            except DesignServiceUnavailable as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self._show_error(msg))
            else:
                self.after(0, lambda: self._handle_generation_success(output_path))
            finally:
                self.after(0, lambda: self.generate_button.configure(state="normal"))

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------
    def _handle_generation_success(self, output_path: Path) -> None:
        self.app.config_manager.append_unique(("design", "history"), str(output_path), limit=15)
        self.app.config_manager.set_value("design", "last_preview", value=str(output_path))
        self._preview_path = output_path
        self._load_preview(output_path)
        self.status_label.configure(text=f"Logo oluşturuldu: {output_path.name}")
        self.save_button.configure(state="normal")

    def _show_error(self, message: str) -> None:
        self.status_label.configure(text=message)

    # ------------------------------------------------------------------
    def _load_preview(self, path: Path) -> None:
        if not path.exists():
            self.status_label.configure(text="Dosya bulunamadı.")
            return
        with Image.open(path) as img:
            image = img.copy()
        image.thumbnail((420, 420))
        self._preview_image = ctk.CTkImage(image, size=image.size)
        self.preview_panel.configure(image=self._preview_image, text="")
        self._preview_path = path
        self.save_button.configure(state="normal")

    def _save_preview(self) -> None:
        if not self._preview_path:
            return
        target_dir = get_storage_root() / "designs"
        target_dir.mkdir(parents=True, exist_ok=True)
        destination = target_dir / self._preview_path.name
        if destination != self._preview_path:
            destination.write_bytes(self._preview_path.read_bytes())
        self.status_label.configure(text=f"{destination.name} kaydedildi.")


__all__ = ["DesignStudioTab"]
