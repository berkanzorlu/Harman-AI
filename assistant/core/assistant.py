"""High level orchestration for the Harman AI assistant."""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from typing import Iterable, Optional

from .command import Command, CommandContext, CommandRegistry
from .context import AssistantContext


class UnknownCommandError(RuntimeError):
    """Raised when a text instruction cannot be resolved to a command."""


@dataclass
class AssistantResponse:
    """Structured response returned after executing a command."""

    text: str
    command: Optional[str] = None


class JarvisAssistant:
    """Lightweight command dispatcher that mimics Jarvis-style behaviour."""

    def __init__(self, context: Optional[AssistantContext] = None) -> None:
        self.context = context or AssistantContext()
        self.registry = CommandRegistry()
        self._bootstrap_default_commands()

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------
    def register(self, command: Command) -> None:
        self.registry.register(command)

    def register_many(self, commands: Iterable[Command]) -> None:
        for command in commands:
            self.register(command)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def handle_text(self, text: str) -> AssistantResponse:
        text = text.strip()
        if not text:
            return AssistantResponse("Komut algılanamadı, lütfen yeniden deneyin.")

        parts = shlex.split(text)
        command_name = parts[0]
        args = parts[1:]
        command = self.registry.resolve(command_name)
        if command is None:
            raise UnknownCommandError(f"Tanımsız komut: {command_name}")

        context = CommandContext(text=text)
        for index, argument in enumerate(args):
            context.with_param(str(index), argument)
        result = command.handler(context)
        return AssistantResponse(text=result, command=command.name)

    # ------------------------------------------------------------------
    # Bootstrap
    # ------------------------------------------------------------------
    def _bootstrap_default_commands(self) -> None:
        from assistant.automation import apps, excel, files

        def help_handler(_: CommandContext) -> str:
            lines = ["Kullanabileceğiniz komutlar:"]
            for command in self.registry.all():
                lines.append(f"- {command.name}: {command.description}")
            return "\n".join(lines)

        def context_handler(_: CommandContext) -> str:
            return self.context.summary()

        def open_app_handler(ctx: CommandContext) -> str:
            target = ctx.get("0")
            if not target:
                return "Açmak istediğiniz uygulamayı belirtmelisiniz."
            apps.launch_application(target)
            return f"{target} uygulaması açılıyor."

        def close_app_handler(ctx: CommandContext) -> str:
            target = ctx.get("0")
            if not target:
                return "Kapatmak istediğiniz uygulamayı belirtmelisiniz."
            closed = apps.terminate_process(target)
            if closed:
                return f"{target} kapatıldı."
            return f"{target} süreci bulunamadı veya kapatılamadı."

        def search_handler(ctx: CommandContext) -> str:
            term = ctx.get("0") or ""
            base = ctx.get("1")
            results = files.search_files(term, base_path=base)
            if not results:
                return "Eşleşen dosya bulunamadı."
            lines = ["Bulunan dosyalar:"]
            lines.extend(results[:10])
            if len(results) > 10:
                lines.append(f"… toplam {len(results)} sonuç")
            return "\n".join(lines)

        def delete_handler(ctx: CommandContext) -> str:
            path = ctx.get("0")
            if not path:
                return "Silmek istediğiniz dosyanın yolunu belirtmelisiniz."
            files.safe_delete(path)
            return f"{path} dosyası geri dönüşüm kutusuna taşındı."

        def excel_write_handler(ctx: CommandContext) -> str:
            workbook = ctx.get("0")
            sheet = ctx.get("1", "Sheet1")
            cell = ctx.get("2", "A1")
            value = ctx.get("3", "")
            if not workbook:
                return "Çalışma kitabı adını belirtmelisiniz."
            excel.write_cell(workbook, sheet_name=sheet, cell=cell, value=value)
            return f"Excel dosyası güncellendi: {workbook} → {sheet}!{cell}"

        self.register_many(
            [
                Command("yardim", "Komut listesini gösterir.", help_handler, aliases=("help",)),
                Command("baglam", "Etkin yetenekleri listeler.", context_handler, aliases=("context",)),
                Command("uygulama_ac", "Uygulama veya dosya açar.", open_app_handler, aliases=("open",)),
                Command("uygulama_kapat", "Belirtilen süreci kapatır.", close_app_handler, aliases=("close",)),
                Command("dosya_ara", "Dosya sisteminde arama yapar.", search_handler, aliases=("search",)),
                Command("dosya_sil", "Dosyayı geri dönüşüm kutusuna taşır.", delete_handler, aliases=("delete",)),
                Command("excel_yaz", "Excel hücresine değer yazar.", excel_write_handler, aliases=("excel_write",)),
            ]
        )

