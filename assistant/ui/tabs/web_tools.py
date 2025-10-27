"""Web automation helpers tab."""
from __future__ import annotations

import webbrowser
import customtkinter as ctk

from assistant.automation import web as web_tools

from .base import BaseTab, NEON_PRIMARY, TEXT_PRIMARY, TEXT_MUTED


class WebToolsTab(BaseTab):
    """Allow quick access to search and browsing shortcuts."""

    def __init__(self, master, app: "HarmanDesktopApp") -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=1)

        self.main_frame = self.create_section("Arama ve Gezinme", 0, 0)
        self.history_frame = self.create_section("Son 10 Arama", 1, 0)

        self._build_actions()
        self._build_history()
        self.refresh()

    # ------------------------------------------------------------------
    def _build_actions(self) -> None:
        frame = ctk.CTkFrame(self.main_frame, fg_color="#1f2233", corner_radius=10)
        frame.pack(fill="x", padx=12, pady=(0, 12))

        ctk.CTkLabel(frame, text="Google Araması", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=16, pady=(12, 4)
        )
        self.google_entry = ctk.CTkEntry(frame, placeholder_text="Aramak istediğiniz ifadeyi yazın")
        self.google_entry.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkButton(
            frame,
            text="Ara",
            fg_color=NEON_PRIMARY,
            hover_color="#5f3bd9",
            command=self._search_google,
        ).pack(anchor="e", padx=16, pady=(0, 12))

        separator = ctk.CTkFrame(frame, height=2, fg_color="#2a2d3e")
        separator.pack(fill="x", padx=16, pady=8)

        ctk.CTkLabel(frame, text="YouTube", text_color=TEXT_PRIMARY, font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=16, pady=(12, 4)
        )
        self.youtube_entry = ctk.CTkEntry(frame, placeholder_text="YouTube'da aramak istediğiniz video")
        self.youtube_entry.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkButton(
            frame,
            text="Video Aç",
            fg_color=NEON_PRIMARY,
            hover_color="#5f3bd9",
            command=self._search_youtube,
        ).pack(anchor="e", padx=16, pady=(0, 12))

        separator2 = ctk.CTkFrame(frame, height=2, fg_color="#2a2d3e")
        separator2.pack(fill="x", padx=16, pady=8)

        button_row = ctk.CTkFrame(frame, fg_color="#1f2233")
        button_row.pack(fill="x", padx=12, pady=(4, 12))

        ctk.CTkButton(
            button_row,
            text="Resmi siteyi aç",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            command=self._open_official_site,
        ).pack(side="left", padx=6, pady=6)

        ctk.CTkButton(
            button_row,
            text="Tarayıcı aç",
            fg_color="#2c3050",
            hover_color="#5f3bd9",
            command=self._open_browser,
        ).pack(side="left", padx=6, pady=6)

    # ------------------------------------------------------------------
    def _build_history(self) -> None:
        self.history_list = ctk.CTkScrollableFrame(self.history_frame, fg_color="#1f2233", corner_radius=10)
        self.history_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        ctk.CTkLabel(
            self.history_list,
            text="Son 10 web araması",
            text_color=NEON_PRIMARY,
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", padx=10, pady=(10, 6))

    # ------------------------------------------------------------------
    def refresh(self) -> None:  # pragma: no cover - UI updates
        history = self.app.config_manager.get_value("web_tools", "recent_searches", default=[]) or []
        for widget in list(self.history_list.winfo_children())[1:]:
            widget.destroy()
        for entry in history:
            ctk.CTkLabel(
                self.history_list,
                text=f"• {entry}",
                text_color=TEXT_MUTED,
                font=("Segoe UI", 12),
                anchor="w",
                justify="left",
            ).pack(anchor="w", padx=14, pady=4)

    # ------------------------------------------------------------------
    def _search_google(self) -> None:
        query = self.google_entry.get().strip()
        if not query:
            return
        web_tools.open_google_search(query)
        self.app.config_manager.append_unique(("web_tools", "recent_searches"), f"Google: {query}", limit=10)
        self.refresh()

    def _search_youtube(self) -> None:
        query = self.youtube_entry.get().strip()
        if not query:
            return
        result = web_tools.search_youtube(query)
        if result.results:
            web_tools.open_url(result.results[0].url)
        else:
            web_tools.open_url(result.search_url)
        self.app.config_manager.append_unique(("web_tools", "recent_searches"), f"YouTube: {query}", limit=10)
        self.refresh()

    def _open_official_site(self) -> None:
        web_tools.open_url("https://www.tjk.org")
        self.app.config_manager.append_unique(("web_tools", "recent_searches"), "Resmi site: TJK", limit=10)
        self.refresh()

    def _open_browser(self) -> None:
        webbrowser.open_new("https://www.google.com")


__all__ = ["WebToolsTab"]
