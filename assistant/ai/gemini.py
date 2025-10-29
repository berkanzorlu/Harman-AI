"""Gemini planner integration for Harman AI."""

from __future__ import annotations

import json
import logging
import os
from typing import List, Optional, Sequence, Tuple

try:  # pragma: no cover - optional dependency
    import google.generativeai as genai
except Exception:  # pragma: no cover - graceful fallback when library missing
    genai = None  # type: ignore

from assistant.memory import recall_context

from .planner_types import LearningPlan, PlannerResult, PlannerUnavailable
from .prompt import HARMAN_SYSTEM_PROMPT


LOGGER = logging.getLogger(__name__)

_DEFAULT_MODEL = os.getenv("HARMAN_GEMINI_MODEL", "gemini-1.5-flash-latest")


class GeminiPlanner:
    """Use Google's Gemini model to interpret natural-language requests."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        history_turns: int = 5,
        model: Optional[str] = None,
    ) -> None:
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise PlannerUnavailable("Gemini API anahtarı bulunamadı.")
        if genai is None:
            raise PlannerUnavailable("google-generativeai paketi yüklü değil.")

        self.history_turns = history_turns
        self._history: List[Tuple[str, str]] = []
        self._model_name = model or _DEFAULT_MODEL

        try:
            genai.configure(api_key=key)
            self._model = genai.GenerativeModel(self._model_name)
        except Exception as exc:  # pragma: no cover - runtime guard
            raise PlannerUnavailable(f"Gemini modeli yüklenemedi: {exc}") from exc

    # ------------------------------------------------------------------
    def plan(self, user_input: str) -> PlannerResult:
        system_content = self._build_system_prompt(user_input)
        user_content = self._build_instruction(user_input)
        response_text = self._generate_response(system_content, user_content)
        data = self._parse_json_payload(response_text)
        if data is None:
            LOGGER.warning("Gemini çıktısı JSON formatında değil: %s", response_text)
            data = {"say": response_text.strip() or "Hazırım.", "command": None}

        say = str(data.get("say") or "Hazırım.")
        command = data.get("command")
        if isinstance(command, str):
            command = command.strip() or None
        else:
            command = None

        self._remember(user_input, say)
        return PlannerResult(say=say, command=command)

    def learn(self, user_input: str, available_commands: Sequence[str]) -> LearningPlan:
        system_content = self._build_system_prompt(user_input)
        instruction = self._build_learning_instruction(user_input, available_commands)
        response_text = self._generate_response(system_content, instruction)
        data = self._parse_json_payload(response_text)
        if data is None:
            LOGGER.warning("Gemini öğrenme çıktısı JSON formatında değil: %s", response_text)
            data = {}

        say = str(data.get("say") or "Yeni komutu öğrendim.")
        commands: List[str] = []
        commands_payload = data.get("commands")
        if isinstance(commands_payload, list):
            for entry in commands_payload:
                if isinstance(entry, str) and entry.strip():
                    commands.append(entry.strip())
        notes = str(data.get("notes") or "")
        return LearningPlan(say=say, commands=commands, notes=notes)

    # ------------------------------------------------------------------
    def _remember(self, user_text: str, assistant_text: str) -> None:
        self._history.append((user_text, assistant_text))
        if len(self._history) > self.history_turns:
            self._history = self._history[-self.history_turns :]

    def _build_system_prompt(self, user_input: str) -> str:
        context_block = recall_context(user_input)
        history_lines: List[str] = []
        for user, assistant in self._history:
            history_lines.append(f"Berkan: {user}")
            history_lines.append(f"Harman: {assistant}")
        history_block = "\n".join(history_lines) if history_lines else "(Geçmiş yok)"
        return (
            f"{HARMAN_SYSTEM_PROMPT}\n\n"
            f"Önceki diyalog: \n{history_block}\n\n"
            f"Bellek özeti:\n{context_block}"
        )

    def _build_instruction(self, user_input: str) -> str:
        return OpenRouterStylePrompts.build_instruction(user_input)

    def _build_learning_instruction(self, user_input: str, available_commands: Sequence[str]) -> str:
        return OpenRouterStylePrompts.build_learning_instruction(user_input, available_commands)

    def _generate_response(self, system_content: str, user_content: str) -> str:
        messages = [
            {
                "role": "user",
                "parts": [
                    {"text": system_content},
                ],
            },
            {
                "role": "user",
                "parts": [
                    {"text": user_content},
                ],
            },
        ]

        try:
            response = self._model.generate_content(
                messages,
                generation_config={"response_mime_type": "application/json"},
            )
        except Exception as exc:  # pragma: no cover - runtime guard
            raise PlannerUnavailable(f"Gemini isteği başarısız: {exc}") from exc

        if hasattr(response, "text") and response.text:
            return response.text
        if getattr(response, "candidates", None):
            for candidate in response.candidates:
                parts = getattr(candidate, "content", None)
                if not parts:
                    continue
                text = "".join(getattr(part, "text", "") for part in parts.parts)
                if text:
                    return text
        LOGGER.warning("Gemini yanıtı beklenen formatta değil: %s", response)
        return "{}"

    def _parse_json_payload(self, raw_text: str) -> Optional[dict]:
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError:
            trimmed = raw_text.strip()
            if "{" in trimmed and "}" in trimmed:
                candidate = trimmed[trimmed.find("{") : trimmed.rfind("}") + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    return None
            return None


class OpenRouterStylePrompts:
    """Reuse the OpenRouter prompt logic so both planners behave consistently."""

    @staticmethod
    def build_instruction(user_input: str) -> str:
        command_rules = (
            "Kullanıcının isteği bir eylem gerektiriyorsa, mevcut komut kümesinden uygun olanı seç. "
            "Gerekirse birden fazla komutu sırayla çalıştır; her komutu ayrı satıra yaz. "
            "Desteklenen komutlar: yardim, baglam, uygulama_ac <uygulama>, uygulama_kapat <süreç>, "
            "dosya_ara <aranan> [klasör], dosya_sil <yol>, dosya_kalici_sil <yol>, klasor_olustur <yol>, "
            "dosya_olustur <yol> [icerik], dosya_ekle <yol> <icerik>, html_bakim <klasör>, medya <aksiyon>, "
            "tasarim_logo <aciklama> [--konum <klasör>], ses_ayarla <yuzde>, ses_artir [miktar], ses_azalt [miktar], ses_durum, ses_ton <isim>, "
            "sistem_yeniden_baslat [saniye], powershell <komut> [wait=evet/hayir], fare_hareket <x> <y> [süre], "
            "fare_tikla [buton] [adet] [aralık], fare_scroll <miktar>, klavye_yaz <metin>, klavye_tus <tuş...>, "
            "excel_yaz <dosya> <sayfa> <hücre> <değer>, web_ac <adres>, web_ara <ifade>, web_resmi <ifade>, "
            "youtube_oynat <ifade>, ekran_tikla <hedef>, spotify_oynat [şarkı], spotify_dur, spotify_sonraki, "
            "spotify_onceki, spotify_favori, spotify_necalıyor, self_guncelle <ad> <python_kodu>. "
            "Komut gerekmiyorsa doğal ve duygusal bağ kuran bir sohbet yanıtı ver."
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
            f"Berkan'ın isteği: {user_input}\n\n"
            f"{command_rules}\n\n"
            f"{schema}"
        )

    @staticmethod
    def build_learning_instruction(user_input: str, available_commands: Sequence[str]) -> str:
        commands = ", ".join(sorted({command.strip() for command in available_commands if command.strip()}))
        helper_text = (
            "Aşağıdaki komutları kullanarak Windows'ta eylemler gerçekleştirebilirsin. "
            "Gerekirse birden fazla komutu sıralı olarak üret. "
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
            f"Berkan'ın isteği: {user_input}\n"
            f"Kullanılabilir komutlar: {commands}\n"
            f"Komutlar listede yoksa powershell komutu üretmeye çalış.\n"
            f"{schema}"
        )


__all__ = ["GeminiPlanner"]
