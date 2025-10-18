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

        normalized = text.replace("&&", "\n")
        segments = [line.strip() for line in normalized.splitlines() if line.strip()]
        if not segments:
            return AssistantResponse("Komut algılanamadı, lütfen yeniden deneyin.")
        if len(segments) > 1:
            outputs: list[str] = []
            last_command: Optional[str] = None
            for segment in segments:
                response = self._execute_single(segment)
                outputs.append(response.text)
                last_command = response.command
            return AssistantResponse(text="\n".join(outputs), command=last_command)

        return self._execute_single(segments[0])

    def _execute_single(self, text: str) -> AssistantResponse:
        parts = shlex.split(text)
        if not parts:
            return AssistantResponse("Komut algılanamadı, lütfen yeniden deneyin.")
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
        from assistant.automation import apps, excel, files, system, web

        def help_handler(_: CommandContext) -> str:
            lines = ["Kullanabileceğiniz komutlar:"]
            for command in self.registry.all():
                lines.append(f"- {command.name}: {command.description}")
            return "\n".join(lines)

        def context_handler(_: CommandContext) -> str:
            return self.context.summary()

        def _collect_args(ctx: CommandContext, start: int = 0) -> list[str]:
            pieces: list[str] = []
            index = start
            while True:
                value = ctx.get(str(index))
                if value is None:
                    break
                pieces.append(value)
                index += 1
            return pieces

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

        def permanent_delete_handler(ctx: CommandContext) -> str:
            path = ctx.get("0")
            if not path:
                return "Kalıcı olarak silmek istediğiniz dosyayı belirtmelisiniz."
            files.permanent_delete(path)
            return f"{path} dosyası kalıcı olarak silindi."

        def dir_create_handler(ctx: CommandContext) -> str:
            target = ctx.get("0")
            if not target:
                return "Oluşturmak istediğiniz klasörü belirtmelisiniz."
            directory = files.create_directory(target)
            return f"{directory} klasörü hazır."

        def file_create_handler(ctx: CommandContext) -> str:
            target = ctx.get("0")
            if not target:
                return "Oluşturmak istediğiniz dosyanın yolunu belirtmelisiniz."
            content = " ".join(_collect_args(ctx, start=1))
            file_path = files.create_file(target, content=content)
            return f"{file_path} dosyası oluşturuldu."

        def file_append_handler(ctx: CommandContext) -> str:
            target = ctx.get("0")
            if not target:
                return "Güncellemek istediğiniz dosyanın yolunu belirtmelisiniz."
            content = " ".join(_collect_args(ctx, start=1))
            if not content:
                return "Eklenecek içeriği belirtmelisiniz."
            file_path = files.append_file(target, content if content.startswith("\n") else "\n" + content)
            return f"{file_path} dosyasına içerik eklendi."

        def html_scaffold_handler(ctx: CommandContext) -> str:
            target = ctx.get("0")
            if not target:
                return "Bakım sayfası oluşturulacak klasörü belirtmelisiniz."
            directory = files.create_html_maintenance_site(target)
            return f"{directory} içinde bakım sayfası oluşturuldu."

        def media_handler(ctx: CommandContext) -> str:
            action = ctx.get("0") or "oynat_dur"
            try:
                system.control_media(action)
            except RuntimeError as exc:
                return f"Medya komutu uygulanamadı: {exc}"
            return f"Medya komutu çalıştırıldı: {action}"

        def excel_write_handler(ctx: CommandContext) -> str:
            workbook = ctx.get("0")
            sheet = ctx.get("1", "Sheet1")
            cell = ctx.get("2", "A1")
            value = ctx.get("3", "")
            if not workbook:
                return "Çalışma kitabı adını belirtmelisiniz."
            excel.write_cell(workbook, sheet_name=sheet, cell=cell, value=value)
            return f"Excel dosyası güncellendi: {workbook} → {sheet}!{cell}"

        def web_open_handler(ctx: CommandContext) -> str:
            args = _collect_args(ctx)
            if not args:
                return "Açılacak adresi veya siteyi belirtmelisiniz."
            target = " ".join(args)
            url = web.open_url(target)
            return f"{url} adresi tarayıcıda açılıyor."

        def web_search_handler(ctx: CommandContext) -> str:
            args = _collect_args(ctx)
            if not args:
                return "Aramak istediğiniz ifadeyi belirtmelisiniz."
            query = " ".join(args)
            url = web.open_google_search(query)
            return f"Google araması başlatıldı: {url}"

        def web_official_handler(ctx: CommandContext) -> str:
            args = _collect_args(ctx)
            if not args:
                return "Bulmak istediğiniz resmi siteyi belirtmelisiniz."
            query = " ".join(args)
            opened = web.open_top_search_result(query)
            if opened:
                return f"{opened} sitesi açıldı."
            return "Arama sonuçları tarayıcıya gönderildi."

        def youtube_play_handler(ctx: CommandContext) -> str:
            args = _collect_args(ctx)
            if not args:
                return "YouTube'da aramak istediğiniz başlığı belirtmelisiniz."
            query = " ".join(args)
            opened = web.open_youtube_video(query)
            if opened:
                return f"YouTube'da {opened} açılıyor."
            return "YouTube arama sayfası açıldı."

        self.register_many(
            [
                Command("yardim", "Komut listesini gösterir.", help_handler, aliases=("help",)),
                Command("baglam", "Etkin yetenekleri listeler.", context_handler, aliases=("context",)),
                Command("uygulama_ac", "Uygulama veya dosya açar.", open_app_handler, aliases=("open",)),
                Command("uygulama_kapat", "Belirtilen süreci kapatır.", close_app_handler, aliases=("close",)),
                Command("dosya_ara", "Dosya sisteminde arama yapar.", search_handler, aliases=("search",)),
                Command("dosya_sil", "Dosyayı geri dönüşüm kutusuna taşır.", delete_handler, aliases=("delete",)),
                Command("dosya_kalici_sil", "Dosyayı kalıcı olarak siler.", permanent_delete_handler, aliases=("delete_permanent",)),
                Command("klasor_olustur", "Yeni klasör oluşturur.", dir_create_handler, aliases=("mkdir",)),
                Command("dosya_olustur", "Yeni bir dosya oluşturur.", file_create_handler, aliases=("touch",)),
                Command("dosya_ekle", "Dosyanın sonuna metin ekler.", file_append_handler, aliases=("append",)),
                Command("html_bakim", "Bakım sayfası şablonu oluşturur.", html_scaffold_handler, aliases=("maintenance_site",)),
                Command(
                    "medya",
                    "Sistem medya tuşlarını tetikler.",
                    media_handler,
                    aliases=("medya_kontrol", "media"),
                ),
                Command("excel_yaz", "Excel hücresine değer yazar.", excel_write_handler, aliases=("excel_write",)),
                Command("web_ac", "Belirtilen siteyi açar.", web_open_handler, aliases=("open_site",)),
                Command("web_ara", "İnternette arama yapar.", web_search_handler, aliases=("search_web",)),
                Command("web_resmi", "Resmi siteyi bulup açar.", web_official_handler, aliases=("open_official",)),
                Command("youtube_oynat", "YouTube'da video arar ve açar.", youtube_play_handler, aliases=("youtube",)),
            ]
        )

