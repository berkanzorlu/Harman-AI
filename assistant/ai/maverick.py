"""OpenRouter powered planner for Harman AI."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from assistant.memory import recall_context

from .openrouter_client import OpenRouterError, query_maverick
from .prompt import HARMAN_SYSTEM_PROMPT


LOGGER = logging.getLogger(__name__)


class PlannerUnavailable(RuntimeError):
    """Raised when the OpenRouter planner cannot operate."""


@dataclass
class PlannerResult:
    """Structured output returned by the planner."""

    say: str
    command: Optional[str] = None


@dataclass
class LearningPlan:
    """Represents a set of commands suggested for a new task."""

    say: str
    commands: List[str]
    notes: str = ""


class OpenRouterPlanner:
    """Uses OpenRouter's Maverick model to interpret natural language."""

    def __init__(self, api_key: Optional[str] = None, history_turns: int = 5) -> None:
        self.history_turns = history_turns
        self._history: List[Tuple[str, str]] = []
        self._enabled = bool(api_key or os.getenv("OPENROUTER_API_KEY"))
        if not self._enabled:
            LOGGER.info("OpenRouter API anahtarı bulunamadı, planlayıcı devre dışı.")

    # ------------------------------------------------------------------
    def plan(self, user_input: str) -> PlannerResult:
        if not self._enabled:
            raise PlannerUnavailable("OpenRouter planlayıcısı etkin değil.")

        system_content = self._build_system_prompt(user_input)
        user_content = self._build_instruction(user_input)

        try:
            payload = query_maverick(
                [
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": user_content},
                ]
            )
        except OpenRouterError as exc:  # pragma: no cover - network guard
            raise PlannerUnavailable(str(exc)) from exc

        raw_text = self._extract_text(payload)
        data = self._parse_json_payload(raw_text)
        if data is None:
            LOGGER.warning("Maverick çıktısı JSON formatında değil: %s", raw_text)
            data = {"say": raw_text.strip() or "Hazırım.", "command": None}

        say = str(data.get("say") or "Hazırım.")
        command = data.get("command")
        if isinstance(command, str):
            command = command.strip() or None
        else:
            command = None

        self._remember(user_input, say)
        return PlannerResult(say=say, command=command)

    def learn(self, user_input: str, available_commands: Sequence[str]) -> LearningPlan:
        if not self._enabled:
            raise PlannerUnavailable("OpenRouter planlayıcısı etkin değil.")

        system_content = self._build_system_prompt(user_input)
        user_content = self._build_learning_instruction(user_input, available_commands)

        try:
            payload = query_maverick(
                [
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": user_content},
                ]
            )
        except OpenRouterError as exc:  # pragma: no cover - network guard
            raise PlannerUnavailable(str(exc)) from exc

        raw_text = self._extract_text(payload)
        data = self._parse_json_payload(raw_text)
        if data is None:
            LOGGER.warning("Maverick öğrenme çıktısı JSON formatında değil: %s", raw_text)
            data = {}

        say = str(data.get("say") or "Yeni komutu öğrendim.")
        commands_payload = data.get("commands")
        commands: List[str] = []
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

    def _build_learning_instruction(self, user_input: str, available_commands: Sequence[str]) -> str:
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

    def _extract_text(self, payload: dict) -> str:
        content = self._extract_static_text(payload)
        if not content:
            LOGGER.warning("Maverick yanıtı beklenen formatta değil: %s", payload)
            return "{}"
        return content

    def _parse_json_payload(self, raw_text: str) -> Optional[dict]:
        """Extract JSON content even if the model adds extra prose."""

        try:
            return json.loads(raw_text)
        except json.JSONDecodeError:
            candidate = self._find_json_block(raw_text)
            if candidate is None:
                return None
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                return None

    @staticmethod
    def _find_json_block(raw_text: str) -> Optional[str]:
        start = raw_text.find("{")
        if start == -1:
            return None
        depth = 0
        in_string = False
        escape = False
        for index in range(start, len(raw_text)):
            char = raw_text[index]
            if in_string:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
                continue
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return raw_text[start : index + 1]
        return None

    @staticmethod
    def _extract_static_text(payload: dict) -> str:
        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(message, dict):
                content = message.get("content")
                if isinstance(content, str):
                    return content
        return ""


__all__ = [
    "OpenRouterPlanner",
    "PlannerUnavailable",
    "PlannerResult",
    "LearningPlan",
]


def harman_response(user_input: str) -> str:
    """Return a personality-aware response using Maverick without command parsing."""

    context_block = recall_context(user_input)
    messages = [
        {
            "role": "system",
            "content": f"{HARMAN_SYSTEM_PROMPT}\n\nBellek özeti:\n{context_block}",
        },
        {"role": "user", "content": user_input},
    ]
    try:
        payload = query_maverick(messages)
    except OpenRouterError as exc:  # pragma: no cover - network guard
        LOGGER.warning("OpenRouter yanıtı alınamadı: %s", exc)
        return "Biraz mola verelim mi?"

    text = OpenRouterPlanner._extract_static_text(payload)
    return text.strip() or "Nasıl yardımcı olabilirim?"
__all__.append("harman_response")

