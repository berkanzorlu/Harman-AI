"""Gemini model integration to interpret natural language requests."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

try:  # pragma: no cover - optional dependency
    import google.generativeai as genai
except ImportError:  # pragma: no cover - optional dependency
    genai = None  # type: ignore


LOGGER = logging.getLogger(__name__)


class PlannerUnavailable(RuntimeError):
    """Raised when the Gemini planner cannot be initialised."""


@dataclass
class PlannerResult:
    """Structured output returned by the Gemini planner."""

    say: str
    command: Optional[str] = None


@dataclass
class LearningPlan:
    """Represents a set of commands Gemini suggests for a new task."""

    say: str
    commands: List[str]
    notes: str = ""


class GeminiPlanner:
    """Uses Gemini 2.5 Flash to translate user speech into commands."""

    def __init__(self, api_key: Optional[str], model: str = "gemini-2.5-flash", history_turns: int = 5) -> None:
        self.api_key = api_key
        self.model_name = model
        self.history_turns = history_turns
        self._history: List[Tuple[str, str]] = []
        self._model = None
        if not api_key:
            LOGGER.info("Gemini API anahtarı bulunamadı, planlayıcı devre dışı.")
            return
        if genai is None:
            raise PlannerUnavailable("google-generativeai kütüphanesi yüklü değil. `pip install google-generativeai`.")
        try:
            genai.configure(api_key=api_key)
            self._model = genai.GenerativeModel(model)
        except Exception as exc:  # pragma: no cover - runtime guard
            raise PlannerUnavailable(f"Gemini modeli başlatılamadı: {exc}") from exc

    # ------------------------------------------------------------------
    def plan(self, user_input: str) -> PlannerResult:
        if not self._model:
            raise PlannerUnavailable("Gemini planlayıcısı etkin değil.")
        prompt = self._build_prompt(user_input)
        try:
            response = self._model.generate_content(
                [
                    {
                        "role": "user",
                        "parts": [prompt],
                    }
                ],
                generation_config={"response_mime_type": "application/json"},
            )
        except Exception as exc:  # pragma: no cover - runtime guard
            raise PlannerUnavailable(f"Gemini isteği başarısız oldu: {exc}") from exc

        raw_text = getattr(response, "text", None) or ""
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError:
            LOGGER.warning("Gemini çıktısı JSON formatında değil: %s", raw_text)
            payload = {"say": raw_text.strip() or "Nasıl yardımcı olabilirim?", "command": None}

        say = str(payload.get("say") or "")
        command = payload.get("command")
        if isinstance(command, str):
            command = command.strip() or None
        else:
            command = None

        self._remember(user_input, say)
        return PlannerResult(say=say or "Hazırım.", command=command)

    def learn(self, user_input: str, available_commands: Sequence[str]) -> LearningPlan:
        if not self._model:
            raise PlannerUnavailable("Gemini planlayıcısı etkin değil.")
        prompt = self._build_learning_prompt(user_input, available_commands)
        try:
            response = self._model.generate_content(
                [
                    {
                        "role": "user",
                        "parts": [prompt],
                    }
                ],
                generation_config={"response_mime_type": "application/json"},
            )
        except Exception as exc:  # pragma: no cover - runtime guard
            raise PlannerUnavailable(f"Gemini isteği başarısız oldu: {exc}") from exc

        raw_text = getattr(response, "text", None) or ""
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError:
            LOGGER.warning("Gemini öğrenme çıktısı JSON formatında değil: %s", raw_text)
            payload = {}

        say = str(payload.get("say") or "Yeni komutu öğrendim.")
        commands_payload = payload.get("commands")
        commands: List[str] = []
        if isinstance(commands_payload, list):
            for entry in commands_payload:
                if isinstance(entry, str) and entry.strip():
                    commands.append(entry.strip())
        notes = str(payload.get("notes") or "")
        return LearningPlan(say=say, commands=commands, notes=notes)

    # ------------------------------------------------------------------
    def _remember(self, user_text: str, assistant_text: str) -> None:
        self._history.append((user_text, assistant_text))
        if len(self._history) > self.history_turns:
            self._history = self._history[-self.history_turns :]

    def _build_prompt(self, user_input: str) -> str:
        history_lines: List[str] = []
        for user, assistant in self._history:
            history_lines.append(f"Kullanıcı: {user}")
            history_lines.append(f"Harman: {assistant}")
        history_block = "\n".join(history_lines) if history_lines else "(Geçmiş konuşma yok)"
        instructions = (
            "Sen Harman adında Türkçe konuşan bir masaüstü yapay zekâ asistanısın. "
            "Kullanıcının Windows bilgisayarını sesle kontrol etmesine yardım ediyorsun. "
            "Yanıt verirken samimi ve kısa konuşmalar yap."
        )
        command_rules = (
            "Kullanıcının isteği bir eylem gerektiriyorsa, mevcut komut kümesinden uygun olanları seç. "
            "Gerekirse birden fazla komutu sırayla çalıştır; her komutu ayrı satıra yaz. "
            "Desteklenen komutlar: yardim, baglam, uygulama_ac <uygulama>, uygulama_kapat <süreç>, "
            "dosya_ara <aranan> [klasör], dosya_sil <yol>, dosya_kalici_sil <yol>, klasor_olustur <yol>, "
            "dosya_olustur <yol> [icerik], dosya_ekle <yol> <icerik>, html_bakim <klasör>, medya <aksiyon>, "
            "tasarim_logo <aciklama> [--konum <klasör>], "
            "ses_ayarla <yuzde>, ses_artir [miktar], ses_azalt [miktar], ses_durum, "
            "sistem_yeniden_baslat [saniye], powershell <komut> [wait=evet/hayir], "
            "fare_hareket <x> <y> [süre], fare_tikla [buton] [adet] [aralık], fare_scroll <miktar>, "
            "klavye_yaz <metin>, klavye_tus <tuş...>, excel_yaz <dosya> <sayfa> <hücre> <değer>, "
            "web_ac <adres>, web_ara <ifade>, web_resmi <ifade>, youtube_oynat <ifade>, ekran_tikla <hedef>, "
            "spotify_oynat [şarkı], spotify_dur, spotify_sonraki, spotify_onceki, spotify_favori, spotify_necalıyor, "
            "self_guncelle <ad> <python_kodu>. "
            "Komut yoksa doğal ve duygusal bağ kuran bir sohbet yanıtı ver."
        )
        schema = (
            "JSON çıktısı üret. Örnek:\n"
            "{\n"
            "  \"say\": \"Kullanıcıya söylenecek kısa cevap\",\n"
            "  \"command\": \"Çalıştırılacak komut\"\n"
            "}\n"
            "Komut gerekmiyorsa `command` alanını null bırak."
        )
        return (
            f"{instructions}\n\n"
            f"Geçmiş:\n{history_block}\n\n"
            f"Yeni kullanıcı isteği: {user_input}\n\n"
            f"{command_rules}\n\n"
            f"{schema}"
        )

    def _build_learning_prompt(self, user_input: str, available_commands: Sequence[str]) -> str:
        commands = ", ".join(sorted({command.strip() for command in available_commands if command.strip()}))
        helper_text = (
            "Aşağıdaki komutları kullanarak Windows'ta eylemler gerçekleştirebilirsin. "
            "Gerekiyorsa birden fazla komutu sıralı olarak üret. "
            "Her komutu mevcut listeden seç veya powershell komutu üretmek için `powershell <komut>` yaz."
        )
        schema = (
            "JSON formatında çıktı ver. Örnek:\n"
            "{\n"
            "  \"say\": \"Kullanıcıya söylenecek cümle\",\n"
            "  \"commands\": [\"komut argüman\", ...],\n"
            "  \"notes\": \"isteğe bağlı açıklama\"\n"
            "}"
        )
        return (
            f"{helper_text}\n"
            f"Kullanıcı isteği: {user_input}\n"
            f"Kullanılabilir komutlar: {commands}\n"
            f"Komutlar listede yoksa powershell komutu üretmeye çalış.\n"
            f"{schema}"
        )


__all__ = ["GeminiPlanner", "PlannerResult", "LearningPlan", "PlannerUnavailable"]

