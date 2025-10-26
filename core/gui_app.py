"""
Author: Harman AI Codex Team
Purpose: Tkinter-based graphical client for Harman AI Supreme demo flows.
TODOs:
    - Replace demo widgets with production-grade MVVM binding to WPF frontend.
    - Style interface with custom theme and iconography assets.
"""
from __future__ import annotations

import queue
from dataclasses import dataclass
from typing import Optional

import tkinter as tk
from tkinter import ttk

from core.orchestrator import Orchestrator, bootstrap_demo_orchestrator
from core.voice_assistant import VoiceAssistant, VoiceAssistantConfig


@dataclass
class ConversationEntry:
    """Represents a message exchange rendered in the GUI."""

    author: str
    message: str


class HarmanAIGUIApplication:
    """Simple Tkinter application that surfaces orchestrator interactions."""

    def __init__(
        self,
        orchestrator: Optional[Orchestrator] = None,
        enable_voice: bool = True,
    ) -> None:
        self._orchestrator = orchestrator or bootstrap_demo_orchestrator()
        self._root = tk.Tk()
        self._root.title("Harman AI Supreme")
        self._root.geometry("900x600")
        self._root.configure(bg="#0f172a")

        self._ui_queue: "queue.Queue[ConversationEntry]" = queue.Queue()
        self._voice_assistant: Optional[VoiceAssistant] = None
        if enable_voice:
            self._voice_assistant = VoiceAssistant(
                orchestrator=self._orchestrator,
                config=VoiceAssistantConfig(listen_duration=4.0),
            )
            self._voice_assistant.set_result_callback(self._handle_voice_result)

        self._build_layout()
        self._root.after(150, self._poll_queue)

    def _build_layout(self) -> None:
        """Construct all GUI widgets."""

        main_frame = ttk.Frame(self._root, padding=20)
        main_frame.pack(expand=True, fill=tk.BOTH)

        self._chat_display = tk.Text(
            main_frame,
            height=20,
            state=tk.DISABLED,
            wrap=tk.WORD,
            bg="#1e293b",
            fg="#f8fafc",
            font=("Segoe UI", 11),
        )
        self._chat_display.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        input_frame = ttk.Frame(main_frame)
        input_frame.pack(fill=tk.X, pady=(12, 0))

        self._input_var = tk.StringVar()
        self._entry = ttk.Entry(input_frame, textvariable=self._input_var, font=("Segoe UI", 11))
        self._entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._entry.bind("<Return>", self._on_send_clicked)

        send_button = ttk.Button(input_frame, text="Gönder", command=self._on_send_clicked)
        send_button.pack(side=tk.LEFT, padx=(8, 0))

        controls_frame = ttk.Frame(main_frame)
        controls_frame.pack(fill=tk.X, pady=(16, 0))

        self._status_var = tk.StringVar(value="Hazır")
        status_label = ttk.Label(controls_frame, textvariable=self._status_var)
        status_label.pack(side=tk.LEFT)

        if self._voice_assistant is not None:
            listen_button = ttk.Button(controls_frame, text="Dinlemeyi Başlat", command=self._toggle_listening)
            listen_button.pack(side=tk.RIGHT)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#0f172a")
        style.configure("TLabel", background="#0f172a", foreground="#f8fafc")
        style.configure("TButton", font=("Segoe UI", 11))
        style.configure("TEntry", fieldbackground="#1e293b", foreground="#f8fafc")

    def run(self) -> None:
        """Start the Tkinter main loop."""

        self._entry.focus_set()
        self._root.mainloop()

    # ------------------------------------------------------------------
    # Voice assistant integration
    # ------------------------------------------------------------------
    def _toggle_listening(self) -> None:
        if self._voice_assistant is None:
            self._status_var.set("Sesli asistan devre dışı")
            return

        if self._voice_assistant.is_listening:
            self._voice_assistant.stop_listening()
            self._status_var.set("Dinleme durduruldu")
        else:
            self._voice_assistant.start_listening()
            self._status_var.set("Dinliyor...")

    def _handle_voice_result(self, user_text: str, payload: dict) -> None:
        self._ui_queue.put(ConversationEntry(author="Kullanıcı", message=user_text))
        response = payload.get("response", {}).get("message", "")
        if response:
            self._ui_queue.put(ConversationEntry(author="Harman AI", message=response))

    # ------------------------------------------------------------------
    # Text chat handling
    # ------------------------------------------------------------------
    def _on_send_clicked(self, _event: Optional[tk.Event] = None) -> None:  # type: ignore[override]
        text = self._input_var.get().strip()
        if not text:
            return
        self._input_var.set("")
        self._append_message("Kullanıcı", text)
        payload = self._orchestrator.handle_user_input(text)
        response = payload.get("response", {}).get("message", "")
        self._append_message("Harman AI", response)

    def _append_message(self, author: str, message: str) -> None:
        self._chat_display.config(state=tk.NORMAL)
        self._chat_display.insert(tk.END, f"{author}: {message}\n")
        self._chat_display.config(state=tk.DISABLED)
        self._chat_display.see(tk.END)

    def _poll_queue(self) -> None:
        while not self._ui_queue.empty():
            entry = self._ui_queue.get()
            self._append_message(entry.author, entry.message)
        self._root.after(150, self._poll_queue)


__all__ = ["HarmanAIGUIApplication"]
