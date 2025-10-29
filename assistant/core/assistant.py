"""High level orchestration for the Harman AI assistant."""

from __future__ import annotations

import importlib
import logging
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional, cast

from assistant.learning import KnowledgeStore, LearningManager, SelfUpdateWorkspace
from assistant.logging_utils import (
    disable_debug_logging,
    enable_debug_logging,
    get_log_file_path,
    is_debug_logging_enabled,
    setup_logging,
)
from assistant.self_repair import SelfRepairManager, ensure_package
from assistant.speech.speech import DEFAULT_VOICE_TONE
from assistant.speech.voices import XTTS_SPEAKERS

LOGGER = logging.getLogger(__name__)

from .command import Command, CommandContext, CommandRegistry
from .context import AssistantContext


class UnknownCommandError(RuntimeError):
    """Raised when a text instruction cannot be resolved to a command."""


@dataclass
class AssistantResponse:
    """Structured response returned after executing a command."""

    text: str
    command: Optional[str] = None
    success: bool = True


class CommandFailed(RuntimeError):
    """Raised by command handlers when an action could not be completed."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class JarvisAssistant:
    """Lightweight command dispatcher that mimics Jarvis-style behaviour."""

    def __init__(
        self,
        context: Optional[AssistantContext] = None,
        knowledge_store: Optional[KnowledgeStore] = None,
        learning_manager: Optional[LearningManager] = None,
        self_update_workspace: Optional[SelfUpdateWorkspace] = None,
    ) -> None:
        setup_logging()

        self.context = context or AssistantContext()
        self.registry = CommandRegistry()
        self.knowledge = knowledge_store or KnowledgeStore()
        self.learning = learning_manager or LearningManager(self.knowledge)
        self.self_updates = self_update_workspace or SelfUpdateWorkspace(self.knowledge)
        self._debug_enabled = False
        self._log_file_path = str(get_log_file_path())
        self._voice_lookup = {voice.lower(): voice for voice in XTTS_SPEAKERS}
        self._voice_tone = self._resolve_voice_choice(
            self._load_stored_voice_tone()
        ) or DEFAULT_VOICE_TONE
        self.on_voice_tone_change: Optional[Callable[[str], None]] = None
        self._maintenance_mode = False
        self._banned_keywords: set[str] = set()
        self._banned_actions: set[str] = set()
        self._announcement: Optional[str] = None
        self.self_repair = SelfRepairManager()
        self._restore_debug_state()
        self._bootstrap_default_commands()
        try:
            self.self_updates.apply_all(self)
        except Exception:  # pragma: no cover - defensive guard
            pass

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------
    def register(self, command: Command) -> None:
        self.registry.register(command)

    def register_many(self, commands: Iterable[Command]) -> None:
        for command in commands:
            self.register(command)

    # ------------------------------------------------------------------
    # Voice helpers
    # ------------------------------------------------------------------
    def _load_stored_voice_tone(self) -> str:
        record = self.knowledge.recall("settings.voice", "tone")
        if isinstance(record, dict):
            value = record.get("value")
            if isinstance(value, str) and value.strip():
                return value
        return DEFAULT_VOICE_TONE

    def _resolve_voice_choice(self, choice: Optional[str]) -> Optional[str]:
        if not choice:
            return None
        token = " ".join(str(choice).strip().lower().split())
        if not token:
            return None
        lookup = getattr(self, "_voice_lookup", {voice.lower(): voice for voice in XTTS_SPEAKERS})
        if token in lookup:
            return lookup[token]
        if "erkek" in token:
            return lookup.get("andrew chipper", "Andrew Chipper")
        if any(word in token for word in ("kadın", "kadin")):
            return lookup.get("tanja adelina", "Tanja Adelina")
        for key, value in lookup.items():
            if token in key:
                return value
        return None

    def _update_voice_tone(self, tone: str, persist: bool = True) -> str:
        resolved = self._resolve_voice_choice(tone) or DEFAULT_VOICE_TONE
        self._voice_tone = resolved
        if persist:
            self.knowledge.remember("settings.voice", "tone", {"value": resolved})
        if self.on_voice_tone_change:
            try:
                self.on_voice_tone_change(resolved)
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.warning("Ses sentezleyici güncellenemedi: %s", exc)
        return resolved

    def get_voice_tone(self) -> str:
        return self._voice_tone

    # ------------------------------------------------------------------
    # Remote policy controls
    # ------------------------------------------------------------------
    def update_remote_settings(
        self,
        *,
        maintenance_mode: bool = False,
        banned_keywords: Optional[Iterable[str]] = None,
        banned_actions: Optional[Iterable[str]] = None,
        announcement: Optional[str] = None,
    ) -> None:
        self._maintenance_mode = bool(maintenance_mode)
        self._banned_keywords = {
            " ".join(str(value).strip().lower().split())
            for value in (banned_keywords or [])
            if str(value).strip()
        }
        self._banned_actions = {
            str(value).strip().lower()
            for value in (banned_actions or [])
            if str(value).strip()
        }
        self._announcement = (
            announcement.strip() if isinstance(announcement, str) and announcement.strip() else None
        )

    def is_maintenance_mode(self) -> bool:
        return self._maintenance_mode

    def announcement(self) -> Optional[str]:
        return self._announcement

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
            success = True
            for segment in segments:
                response = self._execute_single(segment)
                outputs.append(response.text)
                last_command = response.command
                success = success and response.success
            return AssistantResponse(text="\n".join(outputs), command=last_command, success=success)

        return self._execute_single(segments[0])

    def _execute_single(self, text: str) -> AssistantResponse:
        parts = shlex.split(text)
        if not parts:
            return AssistantResponse("Komut algılanamadı, lütfen yeniden deneyin.")
        command_name = parts[0]
        args = parts[1:]
        lowered_text = text.lower()
        if self._maintenance_mode:
            return AssistantResponse("Harman şu anda bakım modunda. Lütfen daha sonra tekrar deneyin.", success=False)
        if any(keyword and keyword in lowered_text for keyword in self._banned_keywords):
            return AssistantResponse("Bu ifade geliştirici tarafından kısıtlandı.", success=False)
        if command_name.lower() in self._banned_actions:
            return AssistantResponse(
                "Bu komut geliştirici tarafından devre dışı bırakıldı.",
                command=command_name,
                success=False,
            )
        command = self.registry.resolve(command_name)
        if command is None:
            raise UnknownCommandError(f"Tanımsız komut: {command_name}")

        context = CommandContext(text=text)
        for index, argument in enumerate(args):
            context.with_param(str(index), argument)
        context.data["knowledge_store"] = self.knowledge
        context.data["learning_manager"] = self.learning
        context.data["self_updates"] = self.self_updates

        LOGGER.debug("Komut yürütülüyor: %s", text)
        attempts = 0
        while attempts < 2:
            try:
                result = command.handler(context)
            except CommandFailed as exc:
                LOGGER.warning("Komut başarısız (%s): %s", command.name, exc.message)
                return AssistantResponse(text=exc.message, command=command.name, success=False)
            except ModuleNotFoundError as exc:
                LOGGER.warning("Modül eksik (%s): %s", command.name, exc)
                fixed = self.self_repair.handle_module_error(exc)
                attempts += 1
                if fixed:
                    LOGGER.info("Eksik paket kuruldu, komut yeniden deneniyor: %s", command.name)
                    importlib.invalidate_caches()
                    continue
                self.self_repair.handle_generic_error(exc)
                return AssistantResponse(
                    text="Gerekli kütüphane yüklenemedi. Daha sonra tekrar deneyin.",
                    command=command.name,
                    success=False,
                )
            except ImportError as exc:
                LOGGER.warning("İçe aktarma hatası (%s): %s", command.name, exc)
                attempts += 1
                package = getattr(exc, "name", "") or ""
                if not package:
                    message = str(exc)
                    if "No module named" in message and "'" in message:
                        try:
                            package = message.split("'")[1]
                        except IndexError:
                            package = ""
                if package and ensure_package(package):
                    LOGGER.info("Eksik bağımlılık kuruldu: %s", package)
                    continue
                self.self_repair.handle_generic_error(exc)
                return AssistantResponse(
                    text="Bir bağımlılık yüklenemedi. Lütfen geliştirici ile iletişime geçin.",
                    command=command.name,
                    success=False,
                )
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.exception("Komut yürütülürken hata oluştu (%s)", command.name)
                self.self_repair.handle_generic_error(exc)
                return AssistantResponse(
                    text=f"Komut çalıştırılırken hata oluştu: {exc}",
                    command=command.name,
                    success=False,
                )
            else:
                LOGGER.debug("Komut tamamlandı (%s)", command.name)
                return AssistantResponse(text=result, command=command.name, success=True)

        return AssistantResponse(
            text="Komut otomatik düzeltme denemelerine rağmen tamamlanamadı.",
            command=command.name,
            success=False,
        )

    # ------------------------------------------------------------------
    # Bootstrap
    # ------------------------------------------------------------------
    def _bootstrap_default_commands(self) -> None:
        from assistant.automation import apps, design, excel, files, spotify, system, vision, web

        def help_handler(_: CommandContext) -> str:
            lines = ["Kullanabileceğiniz komutlar:"]
            for command in self.registry.all():
                lines.append(f"- {command.name}: {command.description}")
            return "\n".join(lines)

        def context_handler(_: CommandContext) -> str:
            return self.context.summary()

        def design_logo_handler(ctx: CommandContext) -> str:
            args = _collect_args(ctx)
            if not args:
                return "Oluşturmak istediğiniz logoyu kısaca tarif edin."

            output_dir: Optional[str] = None
            cleaned_args: list[str] = []
            index = 0
            while index < len(args):
                value = args[index]
                if value in {"--konum", "--klasor", "--dizin"} and index + 1 < len(args):
                    output_dir = args[index + 1]
                    index += 2
                    continue
                cleaned_args.append(value)
                index += 1

            description = " ".join(cleaned_args).strip()
            if not description:
                return "Logo için açıklama algılanamadı."

            try:
                path = design.generate_logo(description, output_dir=output_dir)
            except design.DesignServiceUnavailable as exc:
                raise CommandFailed(str(exc))

            return f"Logo tasarımı hazır: {path}"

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

        def voice_change_handler(ctx: CommandContext) -> str:
            args = _collect_args(ctx)
            if not args:
                showcase = ", ".join(XTTS_SPEAKERS[:6])
                return (
                    "Hangi ses tonunu kullanmamı istersiniz? Örnek seçenekler: "
                    f"{showcase}."
                )
            selection = " ".join(args).strip()
            resolved = self._resolve_voice_choice(selection)
            if not resolved:
                showcase = ", ".join(XTTS_SPEAKERS[:6])
                return (
                    f"{selection} isminde bir ses bulamadım. Örnek seçenekler: {showcase}."
                )
            final = self._update_voice_tone(resolved)
            return f"Ses tonunu {final} olarak güncelledim."

        def open_app_handler(ctx: CommandContext) -> str:
            target = ctx.get("0")
            if not target:
                return "Açmak istediğiniz uygulamayı belirtmelisiniz."
            learning = cast(Optional[LearningManager], ctx.data.get("learning_manager"))
            resolved = target
            if learning:
                remembered = learning.recall_application(target)
                if remembered:
                    resolved = remembered
            try:
                apps.launch_application(resolved)
            except RuntimeError as exc:
                if learning:
                    discovered = learning.discover_application(target)
                    if discovered:
                        try:
                            apps.launch_application(discovered)
                        except RuntimeError as inner_exc:
                            raise CommandFailed(f"{target} açılırken öğrenilen yol denemesi başarısız: {inner_exc}")
                        learning.remember_application(target, discovered)
                        return f"{target} için yeni kısayol öğrenildi ve açıldı."
                raise CommandFailed(f"{target} açılamadı: {exc}")
            else:
                if learning and (resolved != target or Path(resolved).exists()):
                    learning.remember_application(target, resolved)
            return f"{target} uygulaması açılıyor."

        def close_app_handler(ctx: CommandContext) -> str:
            target = ctx.get("0")
            if not target:
                return "Kapatmak istediğiniz uygulamayı belirtmelisiniz."
            learning = cast(Optional[LearningManager], ctx.data.get("learning_manager"))
            identifier = target
            if learning:
                remembered = learning.recall_process(target)
                if remembered:
                    identifier = remembered
            result = apps.terminate_process(identifier)
            if not result.success and learning and identifier != target:
                result = apps.terminate_process(target)
            if result.success:
                image = result.image or identifier
                if learning:
                    learning.remember_process(target, image)
                return f"{target} kapatıldı."
            detail = result.message or "Süreç kapatılamadı."
            if learning:
                learning.store.remember("application.terminate.failures", target, {"detail": detail})
            raise CommandFailed(f"{target} kapatılamadı: {detail}")

        def uninstall_app_handler(ctx: CommandContext) -> str:
            target = ctx.get("0") or ctx.get("target")
            if not target:
                return "Kaldırmak istediğiniz programın adını belirtmelisiniz."
            try:
                message = apps.uninstall_application(target)
            except RuntimeError as exc:
                if learning := cast(Optional[LearningManager], ctx.data.get("learning_manager")):
                    learning.store.remember(
                        "application.uninstall.failures",
                        target,
                        {"detail": str(exc)},
                    )
                raise CommandFailed(str(exc))
            if learning := cast(Optional[LearningManager], ctx.data.get("learning_manager")):
                learning.store.remember("application.uninstall.success", target, {"detail": message})
            return message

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
            try:
                resolved = files.resolve_path(path)
            except Exception:
                resolved = None
            try:
                files.safe_delete(path)
            except FileNotFoundError:
                return "Belirttiğiniz dosya veya klasör bulunamadı."
            target = str(resolved) if resolved is not None else path
            return f"{target} dosyası geri dönüşüm kutusuna taşındı."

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
            try:
                file_path = files.create_file(target, content=content)
            except FileExistsError:
                return "Dosya zaten mevcut. Üzerine yazmak için farklı bir komut kullanın."
            except RuntimeError as exc:
                return f"Dosya oluşturulamadı: {exc}"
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

        def restart_handler(ctx: CommandContext) -> str:
            delay_text = ctx.get("0") or "0"
            try:
                seconds = int(float(delay_text))
            except ValueError:
                return "Yeniden başlatma süresi saniye olarak girilmelidir."
            try:
                system.schedule_restart(seconds)
            except RuntimeError as exc:
                raise CommandFailed(f"Yeniden başlatma planlanamadı: {exc}")
            if seconds <= 0:
                return "Bilgisayar hemen yeniden başlatılıyor."
            return f"Bilgisayar {seconds} saniye sonra yeniden başlatılacak."

        def powershell_handler(ctx: CommandContext) -> str:
            command = " ".join(_collect_args(ctx))
            if not command:
                return "Çalıştırmak istediğiniz PowerShell komutunu yazmalısınız."
            wait_flag = ctx.get("wait")
            wait = True
            if wait_flag is not None:
                wait = wait_flag.lower() not in {"false", "0", "hayır", "hayir", "h", "no"}
            try:
                output = system.run_powershell(command, wait=wait)
            except RuntimeError as exc:
                raise CommandFailed(f"PowerShell komutu çalıştırılamadı: {exc}")
            return output or "PowerShell komutu başarıyla tamamlandı."

        def volume_set_handler(ctx: CommandContext) -> str:
            value_text = ctx.get("0")
            if value_text is None:
                return "Ses seviyesini belirtmelisiniz (0-100)."
            try:
                value = float(value_text.replace("%", ""))
            except ValueError:
                return "Ses seviyesi sayısal olmalıdır."
            try:
                new_level = system.set_system_volume(value)
            except RuntimeError as exc:
                raise CommandFailed(f"Ses seviyesi ayarlanamadı: {exc}")
            return f"Sistem sesi %{int(round(new_level))} seviyesine ayarlandı."

        def volume_adjust_handler(ctx: CommandContext, direction: int) -> str:
            step_text = ctx.get("0") or "5"
            try:
                step = float(step_text)
            except ValueError:
                return "Ses değişimi sayısal olmalıdır."
            try:
                new_level = system.adjust_system_volume(direction * step)
            except RuntimeError as exc:
                raise CommandFailed(f"Ses seviyesi değiştirilemedi: {exc}")
            action = "arttırıldı" if direction > 0 else "azaltıldı"
            return f"Ses {action}, yeni seviye %{int(round(new_level))}."

        def volume_status_handler(_: CommandContext) -> str:
            try:
                level = system.get_system_volume()
            except RuntimeError as exc:
                raise CommandFailed(f"Ses seviyesi okunamadı: {exc}")
            return f"Mevcut sistem sesi %{int(round(level))}."

        def mouse_move_handler(ctx: CommandContext) -> str:
            x_text = ctx.get("0")
            y_text = ctx.get("1")
            duration_text = ctx.get("2") or "0"
            if x_text is None or y_text is None:
                return "Fareyi taşıyabilmek için X ve Y koordinatlarını belirtmelisiniz."
            try:
                x_val = float(x_text)
                y_val = float(y_text)
                duration_val = float(duration_text)
            except ValueError:
                return "Koordinatlar sayısal olmalıdır."
            try:
                system.move_mouse(x_val, y_val, duration=duration_val)
            except RuntimeError as exc:
                return f"Fare hareket ettirilemedi: {exc}"
            return f"Fare {x_val}, {y_val} konumuna taşındı."

        def mouse_click_handler(ctx: CommandContext) -> str:
            button = ctx.get("0") or "left"
            clicks_text = ctx.get("1") or "1"
            interval_text = ctx.get("2") or "0"
            try:
                clicks = int(clicks_text)
                interval = float(interval_text)
            except ValueError:
                return "Tıklama sayısı ve aralığı sayısal olmalıdır."
            try:
                system.click_mouse(button=button, clicks=clicks, interval=interval)
            except RuntimeError as exc:
                return f"Fare tıklaması uygulanamadı: {exc}"
            return f"Fare {button} düğmesiyle {clicks} kez tıklandı."

        def mouse_scroll_handler(ctx: CommandContext) -> str:
            amount_text = ctx.get("0") or "0"
            try:
                amount = int(amount_text)
            except ValueError:
                return "Kaydırma miktarı sayısal olmalıdır."
            try:
                system.scroll_mouse(amount)
            except RuntimeError as exc:
                return f"Kaydırma yapılamadı: {exc}"
            if amount == 0:
                return "Kaydırma yapılmadı."
            direction = "yukarı" if amount > 0 else "aşağı"
            return f"Fare tekerleği {direction} doğru hareket ettirildi."

        def keyboard_type_handler(ctx: CommandContext) -> str:
            content = " ".join(_collect_args(ctx))
            if not content:
                return "Yazılacak metni belirtmelisiniz."
            try:
                system.type_text(content)
            except RuntimeError as exc:
                return f"Klavye yazma işlemi başarısız oldu: {exc}"
            return "Metin klavye üzerinden yazıldı."

        def keyboard_key_handler(ctx: CommandContext) -> str:
            keys = _collect_args(ctx)
            if not keys:
                return "Basılacak tuş veya kısayolları belirtmelisiniz."
            try:
                system.press_keys(*keys)
            except RuntimeError as exc:
                return f"Klavye kısayolu gönderilemedi: {exc}"
            return f"{' + '.join(keys)} kombinasyonu gönderildi."

        def spotify_play_handler(ctx: CommandContext) -> str:
            query = " ".join(_collect_args(ctx)) or None
            try:
                return spotify.play(query=query)
            except RuntimeError as exc:
                return f"Spotify oynatma başlatılamadı: {exc}"

        def spotify_pause_handler(_: CommandContext) -> str:
            try:
                return spotify.pause()
            except RuntimeError as exc:
                return f"Spotify duraklatılamadı: {exc}"

        def spotify_next_handler(_: CommandContext) -> str:
            try:
                return spotify.next_track()
            except RuntimeError as exc:
                return f"Sonraki şarkıya geçilemedi: {exc}"

        def spotify_previous_handler(_: CommandContext) -> str:
            try:
                return spotify.previous_track()
            except RuntimeError as exc:
                return f"Önceki şarkıya dönülemedi: {exc}"

        def spotify_favorite_handler(_: CommandContext) -> str:
            try:
                return spotify.add_current_track_to_favorites()
            except RuntimeError as exc:
                return f"Favoriye eklenemedi: {exc}"

        def spotify_now_playing_handler(_: CommandContext) -> str:
            try:
                return spotify.what_is_playing()
            except RuntimeError as exc:
                return f"Çalan şarkı bilgisi alınamadı: {exc}"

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
            search = web.search_youtube(query)
            if search.results:
                web.open_url(search.results[0].url)
                return f"{search.speakable}. İlk sonucu açıyorum."
            web.open_url(search.search_url)
            return f"{search.speakable}"

        def screen_read_handler(ctx: CommandContext) -> str:
            language = ctx.get("0", "tur+eng")
            try:
                text, path = vision.capture_screen_text(language=language)
            except vision.ScreenInsightUnavailable as exc:
                raise CommandFailed(str(exc))
            finally:
                if "path" in locals() and path:
                    try:
                        Path(path).unlink(missing_ok=True)
                    except OSError:
                        pass
            return text

        def screen_translate_handler(ctx: CommandContext) -> str:
            target_lang = ctx.get("0", "tr")
            try:
                translated = vision.translate_screen(target_language=target_lang)
            except vision.ScreenInsightUnavailable as exc:
                raise CommandFailed(str(exc))
            return f"Ekran çevirisi ({target_lang}):\n{translated}"

        def screen_last_handler(_: CommandContext) -> str:
            _, text, _ = vision.last_capture()
            if text:
                return f"Son ekran kaydı:\n{text}"
            return "Henüz ekran görüntüsü analiz edilmedi."

        def screen_click_handler(ctx: CommandContext) -> str:
            args = _collect_args(ctx)
            if not args:
                return "Tıklamak istediğiniz metni veya görsel yolunu belirtmelisiniz."
            target = " ".join(args)
            language = ctx.get("language", "tur+eng")
            try:
                x, y, mode = vision.click_screen_target(target, language=language)
            except vision.ScreenInsightUnavailable as exc:
                raise CommandFailed(str(exc))
            pretty_mode = "metin" if mode == "text" else "görsel"
            return f"{pretty_mode.capitalize()} eşleşmesi ({x}, {y}) noktasına tıklandı."

        def self_update_handler(ctx: CommandContext) -> str:
            name = ctx.get("0")
            if not name:
                return "Güncelleme adı belirtmelisiniz."
            code_tokens = _collect_args(ctx, 1)
            if not code_tokens:
                return "Güncelleme kodunu belirtmelisiniz."
            workspace = getattr(self, "self_updates", None)
            if workspace is None:
                raise CommandFailed("Kendi kendini geliştirme alanı hazır değil.")
            code = " ".join(code_tokens)
            try:
                return workspace.record_update(name, code, assistant=self)
            except Exception as exc:  # pragma: no cover - runtime guard
                raise CommandFailed(f"Güncelleme uygulanamadı: {exc}") from exc

        def debug_enable_handler(_: CommandContext) -> str:
            if self._debug_enabled and is_debug_logging_enabled():
                return f"Debug modu zaten aktif. Loglar {self._log_file_path} konumuna yazılıyor."
            path = self._enable_debug()
            return f"Debug modu etkinleştirildi. Loglar {path} konumuna kaydediliyor."

        def debug_disable_handler(_: CommandContext) -> str:
            if not self._debug_enabled and not is_debug_logging_enabled():
                return "Debug modu zaten kapalı."
            path = self._disable_debug()
            return f"Debug modu kapatıldı. Son log dosyası {path} altında bulunabilir."

        def debug_status_handler(_: CommandContext) -> str:
            status = "aktif" if self._debug_enabled else "pasif"
            return f"Debug modu {status}. Log konumu: {self._log_file_path}"

        self.register_many(
            [
                Command("yardim", "Komut listesini gösterir.", help_handler, aliases=("help",)),
                Command("baglam", "Etkin yetenekleri listeler.", context_handler, aliases=("context",)),
                Command(
                    "ses_ton",
                    "XTTS ses tonunu değiştirir.",
                    voice_change_handler,
                    aliases=("ses_tonu", "ses_degistir", "sesi_degistir", "voice_tone"),
                ),
                Command("uygulama_ac", "Uygulama veya dosya açar.", open_app_handler, aliases=("open",)),
                Command("uygulama_kapat", "Belirtilen süreci kapatır.", close_app_handler, aliases=("close",)),
                Command(
                    "uygulama_kaldir",
                    "Belirtilen programı kaldırır.",
                    uninstall_app_handler,
                    aliases=("program_kaldir", "uninstall"),
                ),
                Command("dosya_ara", "Dosya sisteminde arama yapar.", search_handler, aliases=("search",)),
                Command("dosya_sil", "Dosyayı geri dönüşüm kutusuna taşır.", delete_handler, aliases=("delete",)),
                Command("dosya_kalici_sil", "Dosyayı kalıcı olarak siler.", permanent_delete_handler, aliases=("delete_permanent",)),
                Command("klasor_olustur", "Yeni klasör oluşturur.", dir_create_handler, aliases=("mkdir",)),
                Command("dosya_olustur", "Yeni bir dosya oluşturur.", file_create_handler, aliases=("touch",)),
                Command("dosya_ekle", "Dosyanın sonuna metin ekler.", file_append_handler, aliases=("append",)),
                Command("html_bakim", "Bakım sayfası şablonu oluşturur.", html_scaffold_handler, aliases=("maintenance_site",)),
                Command(
                    "self_guncelle",
                    "Harman'ın kendini geliştirmesi için kod parçacığı uygular.",
                    self_update_handler,
                    aliases=("self_update",),
                ),
                Command(
                    "tasarim_logo",
                    "OpenRouter destekli logo tasarımı oluşturur.",
                    design_logo_handler,
                    aliases=("logo_olustur", "gorsel_olustur"),
                ),
                Command(
                    "medya",
                    "Sistem medya tuşlarını tetikler.",
                    media_handler,
                    aliases=("medya_kontrol", "media"),
                ),
                Command(
                    "sistem_yeniden_baslat",
                    "Bilgisayarı belirli saniye sonra yeniden başlatır.",
                    restart_handler,
                    aliases=("yeniden_baslat", "restart"),
                ),
                Command("powershell", "PowerShell komutları çalıştırır.", powershell_handler, aliases=("ps",)),
                Command("ses_ayarla", "Sistem sesini yüzdelik ayarlar.", volume_set_handler, aliases=("volume_set",)),
                Command(
                    "ses_artir",
                    "Sistem sesini belirtilen miktarda arttırır.",
                    lambda ctx: volume_adjust_handler(ctx, 1),
                    aliases=("volume_up",),
                ),
                Command(
                    "ses_azalt",
                    "Sistem sesini belirtilen miktarda azaltır.",
                    lambda ctx: volume_adjust_handler(ctx, -1),
                    aliases=("volume_down",),
                ),
                Command("ses_durum", "Geçerli sistem sesini bildirir.", volume_status_handler, aliases=("volume_status",)),
                Command("fare_hareket", "Fare imlecini taşır.", mouse_move_handler, aliases=("mouse_move",)),
                Command("fare_tikla", "Fare ile tıklama yapar.", mouse_click_handler, aliases=("mouse_click",)),
                Command("fare_scroll", "Fare tekerleğini kaydırır.", mouse_scroll_handler, aliases=("mouse_scroll",)),
                Command("klavye_yaz", "Metni klavye ile yazar.", keyboard_type_handler, aliases=("type",)),
                Command(
                    "klavye_tus",
                    "Belirtilen tuş veya kısayolu gönderir.",
                    keyboard_key_handler,
                    aliases=("keyboard", "shortcut"),
                ),
                Command("excel_yaz", "Excel hücresine değer yazar.", excel_write_handler, aliases=("excel_write",)),
                Command("web_ac", "Belirtilen siteyi açar.", web_open_handler, aliases=("open_site",)),
                Command("web_ara", "İnternette arama yapar.", web_search_handler, aliases=("search_web",)),
                Command("web_resmi", "Resmi siteyi bulup açar.", web_official_handler, aliases=("open_official",)),
                Command("youtube_oynat", "YouTube'da video arar ve açar.", youtube_play_handler, aliases=("youtube",)),
                Command("spotify_oynat", "Spotify'da şarkı çalar.", spotify_play_handler, aliases=("spotify_play",)),
                Command("spotify_dur", "Spotify'ı duraklatır.", spotify_pause_handler, aliases=("spotify_pause",)),
                Command("spotify_sonraki", "Sonraki şarkıya geçer.", spotify_next_handler, aliases=("spotify_next",)),
                Command("spotify_onceki", "Önceki şarkıya döner.", spotify_previous_handler, aliases=("spotify_previous",)),
                Command(
                    "spotify_favori",
                    "Çalan şarkıyı favorilere ekler.",
                    spotify_favorite_handler,
                    aliases=("spotify_like", "spotify_save"),
                ),
                Command(
                    "spotify_necalıyor",
                    "Şu an çalan şarkıyı söyler.",
                    spotify_now_playing_handler,
                    aliases=("spotify_now", "spotify_info"),
                ),
                Command("ekran_oku", "Ekrandaki metni OCR ile okur.", screen_read_handler, aliases=("screen_read",)),
                Command(
                    "ekran_cevir",
                    "Ekran metnini belirtilen dile çevirir.",
                    screen_translate_handler,
                    aliases=("screen_translate",),
                ),
                Command("ekran_son", "Son ekran analizini tekrarlar.", screen_last_handler, aliases=("screen_last",)),
                Command(
                    "ekran_tikla",
                    "Ekrandaki metin veya görseli bularak tıklar.",
                    screen_click_handler,
                    aliases=("screen_click",),
                ),
                Command(
                    "debug_ac",
                    "Debug modunu etkinleştirir ve ayrıntılı log kaydı başlatır.",
                    debug_enable_handler,
                    aliases=("debug_on", "debug_enable"),
                ),
                Command(
                    "debug_kapat",
                    "Debug modunu kapatır.",
                    debug_disable_handler,
                    aliases=("debug_off", "debug_disable"),
                ),
                Command(
                    "debug_durum",
                    "Debug modunun durumunu bildirir.",
                    debug_status_handler,
                    aliases=("debug_status",),
                ),
            ]
        )

    # ------------------------------------------------------------------
    # Debug helpers
    # ------------------------------------------------------------------
    def _remember_debug_state(self, enabled: bool) -> None:
        payload = {"value": enabled}
        if self._log_file_path:
            payload["log_file"] = self._log_file_path
        self.knowledge.remember("settings.debug", "enabled", payload)

    def _enable_debug(self, persist: bool = True) -> str:
        LOGGER.info("Debug modu etkinleştiriliyor.")
        path = enable_debug_logging()
        self._debug_enabled = True
        self._log_file_path = str(path)
        if persist:
            self._remember_debug_state(True)
        return self._log_file_path

    def _disable_debug(self, persist: bool = True) -> str:
        LOGGER.info("Debug modu kapatılıyor.")
        path = disable_debug_logging()
        self._debug_enabled = False
        self._log_file_path = str(path)
        if persist:
            self._remember_debug_state(False)
        return self._log_file_path

    def _restore_debug_state(self) -> None:
        record = self.knowledge.recall("settings.debug", "enabled")
        if isinstance(record, dict):
            stored_path = record.get("log_file")
            if stored_path:
                self._log_file_path = str(stored_path)
            if bool(record.get("value")):
                self._enable_debug(persist=False)
            else:
                self._disable_debug(persist=False)
            return

        # No stored state; ensure defaults are applied.
        self._disable_debug(persist=False)
        self._remember_debug_state(False)

