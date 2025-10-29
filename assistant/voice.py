"""Voice-first entry point for the Harman AI assistant."""

from __future__ import annotations

import difflib
import json
import os
import random
import re
import sys
import time
import traceback
import unicodedata
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import requests

from assistant.ai import (
    GeminiPlanner,
    OpenRouterPlanner,
    PlannerResult,
    PlannerUnavailable,
    set_runtime_api_key,
)
from assistant.controller import VoiceAssistantController
from assistant.core.assistant import JarvisAssistant, UnknownCommandError
from assistant.core.context import AssistantContext
from assistant.learning import ConversationMemory
from assistant.licensing import LicenseManager, LicenseState
from assistant.speech.speech import (
    SpeechEngineUnavailable,
    SpeechRecognizer,
    SpeechSynthesizer,
    set_voice_mode_active,
)
from assistant.self_improvement_engine import SelfImprovementEngine
from client.assistant.events import EventClient
from client.assistant.licensing.license_client import LicenseClient


def _print_gpu_status() -> None:
    """Print CUDA availability information for diagnostics."""

    try:
        import torch  # type: ignore
    except Exception as exc:  # pragma: no cover - runtime guard
        print(f"⚠️ GPU durumu belirlenemedi: PyTorch yüklenemedi ({exc})")
        return

    available = torch.cuda.is_available()
    device = "cuda" if available else "cpu"
    print(f"✅ GPU kullanılabilir: {available} | Cihaz: {torch.device(device)}")


def _load_local_api_keys() -> Dict[str, str]:
    """Collect API keys from environment and Harman configuration files."""

    keys: Dict[str, str] = {}

    # Environment variables always win – they reflect the most recent user intent.
    env_openrouter = os.getenv("OPENROUTER_API_KEY", "").strip()
    env_gemini = os.getenv("GEMINI_API_KEY", "").strip()
    if env_openrouter:
        keys["openrouter"] = env_openrouter
    if env_gemini:
        keys["gemini"] = env_gemini

    # Helper to read JSON payloads and merge any API key fields that exist.
    def _merge_from_payload(payload: Dict[str, Any]) -> None:
        api_section = payload.get("api_keys")
        if isinstance(api_section, dict):
            value = api_section.get("openrouter")
            if isinstance(value, str) and value.strip():
                keys.setdefault("openrouter", value.strip())
            value = api_section.get("gemini")
            if isinstance(value, str) and value.strip():
                keys.setdefault("gemini", value.strip())

        settings_section = payload.get("settings")
        if isinstance(settings_section, dict):
            value = settings_section.get("openrouter_api_key")
            if isinstance(value, str) and value.strip():
                keys.setdefault("openrouter", value.strip())
            value = settings_section.get("gemini_api_key")
            if isinstance(value, str) and value.strip():
                keys.setdefault("gemini", value.strip())

    # Assistant package defaults (bundled with the application).
    config_path = Path(__file__).resolve().parents[1] / "config" / "settings.json"
    if config_path.exists():
        try:
            _merge_from_payload(json.loads(config_path.read_text(encoding="utf-8")))
        except Exception:
            pass

    # User-specific configuration maintained by the desktop UI (C:\harman\config.json).
    harman_home = os.getenv("HARMAN_HOME")
    if harman_home:
        user_config = Path(harman_home).expanduser() / "config.json"
        if user_config.exists():
            try:
                _merge_from_payload(json.loads(user_config.read_text(encoding="utf-8")))
            except Exception:
                pass

    return keys


def _deep_merge(target: Dict[str, Any], source: Dict[str, Any]) -> None:
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_merge(target[key], value)
        else:
            target[key] = value


def _load_local_settings() -> Dict[str, Any]:
    settings: Dict[str, Any] = {}

    def _load_json(path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            return {}
        return {}

    config_path = Path(__file__).resolve().parents[1] / "config" / "settings.json"
    base_payload = _load_json(config_path)
    if base_payload:
        _deep_merge(settings, base_payload)

    harman_home = os.getenv("HARMAN_HOME")
    if harman_home:
        user_config_path = Path(harman_home).expanduser() / "config.json"
        user_payload = _load_json(user_config_path)
        if user_payload:
            _deep_merge(settings, user_payload)
            settings_section = user_payload.get("settings")
            if isinstance(settings_section, dict):
                license_url = settings_section.get("license_server_url")
                if isinstance(license_url, str) and license_url.strip():
                    settings.setdefault("license", {})["server_url"] = license_url.strip()
    return settings


def _fetch_remote_config(manager: LicenseManager, state: LicenseState) -> Optional[Dict[str, Any]]:
    server_url = manager.get_server_url()
    jwt = state.jwt or ""
    if not server_url or not jwt:
        return None
    url = f"{server_url.rstrip('/')}/v1/config/assistant"
    try:
        response = requests.get(url, headers={"Authorization": f"Bearer {jwt}"}, timeout=10)
        response.raise_for_status()
        data = response.json()
        if isinstance(data, dict):
            return data
    except Exception as exc:
        print(f"[UYARI] Uzaktan yapılandırma alınamadı: {exc}")
    return None


def _error_message_bundle(language: Optional[str]) -> Dict[str, str]:
    code = (language or "tr").lower()
    if code.startswith("tr"):
        return {
            "start": "Bir hata ile karşılaştım, bunu düzeltmeye çalışıyorum.",
            "success": "Sorun giderildi.",
            "failure": "Sorunu şu anda gideremedim, geliştirici ekibime iletiyorum.",
            "report": "Hata ayrıntılarını geliştirici portalına kaydettim.",
        }
    if code.startswith("de"):
        return {
            "start": "Ein Fehler ist aufgetreten, ich arbeite an der Behebung.",
            "success": "Das Problem wurde behoben.",
            "failure": "Ich konnte es nicht beheben, informiere mein Entwicklerteam.",
            "report": "Ich habe die Details im Entwicklerportal protokolliert.",
        }
    if code.startswith("es"):
        return {
            "start": "Se produjo un error, estoy trabajando en la solución.",
            "success": "El problema se ha resuelto.",
            "failure": "No pude resolverlo, informaré al equipo de desarrollo.",
            "report": "He registrado los detalles en el portal de desarrolladores.",
        }
    return {
        "start": "I ran into an error and I'm working on a fix.",
        "success": "The issue has been resolved.",
        "failure": "I couldn't fix it right now, I'm notifying my developers.",
        "report": "I've logged the details in the developer portal.",
    }


def _post_developer_event(
    manager: LicenseManager,
    state: LicenseState,
    event_type: str,
    payload: Dict[str, Any],
) -> None:
    server_url = manager.get_server_url()
    jwt = state.jwt or ""
    if not server_url or not jwt:
        return
    try:
        try:
            hwid = LicenseClient._hwid()
        except Exception:
            hwid = None
        client = EventClient(server_url, jwt, timeout=10)
        client.publish(event_type, payload, device_hwid=hwid)
    except Exception as exc:
        print(f"[UYARI] Hata günlüğü gönderilemedi: {exc}")


def _apply_remote_policies(
    assistant: JarvisAssistant, config: Optional[Dict[str, Any]]
) -> Dict[str, Optional[str] | bool]:
    banned_keywords: List[str] = []
    banned_actions: List[str] = []
    announcement: Optional[str] = None
    updated_at: Optional[str] = None
    maintenance = False

    if isinstance(config, dict):
        raw_keywords = config.get("banned_keywords")
        if isinstance(raw_keywords, list):
            banned_keywords = [str(value) for value in raw_keywords if str(value).strip()]
        raw_actions = config.get("banned_actions")
        if isinstance(raw_actions, list):
            banned_actions = [str(value) for value in raw_actions if str(value).strip()]
        if isinstance(config.get("announcement"), str):
            announcement = config["announcement"].strip() or None
        raw_updated = config.get("updated_at")
        if isinstance(raw_updated, str):
            updated_at = raw_updated
        maintenance = bool(config.get("maintenance_mode"))

    assistant.update_remote_settings(
        maintenance_mode=maintenance,
        banned_keywords=banned_keywords,
        banned_actions=banned_actions,
        announcement=announcement,
    )

    return {
        "maintenance": maintenance,
        "announcement": announcement,
        "updated_at": updated_at,
    }


def _create_planner(
    preference: str,
    api_keys: Dict[str, str],
    remote_config: Optional[Dict[str, Any]],
) -> Tuple[Optional[object], str]:
    providers = [preference.lower(), "maverick", "gemini"]
    tried = set()
    remote_openrouter_key: Optional[str] = None
    remote_gemini_key: Optional[str] = None
    if isinstance(remote_config, dict):
        raw_openrouter = remote_config.get("openrouter_api_key")
        if isinstance(raw_openrouter, str) and raw_openrouter.strip():
            remote_openrouter_key = raw_openrouter.strip()
        raw_gemini = remote_config.get("gemini_api_key")
        if isinstance(raw_gemini, str) and raw_gemini.strip():
            remote_gemini_key = raw_gemini.strip()
    for provider in providers:
        if provider in tried:
            continue
        tried.add(provider)
        if provider == "gemini":
            key = (
                os.getenv("GEMINI_API_KEY")
                or api_keys.get("gemini")
                or remote_gemini_key
            )
            if not key and isinstance(remote_config, dict):
                candidate = remote_config.get("gemini_api_key")
                if isinstance(candidate, str) and candidate.strip():
                    key = candidate.strip()
            try:
                planner = GeminiPlanner(api_key=key)
                print("[BILGI] Gemini planlayıcısı etkinleştirildi.")
                return planner, "gemini"
            except PlannerUnavailable as exc:
                print(f"Gemini planlayıcısı devre dışı: {exc}")
        else:
            key = (
                os.getenv("OPENROUTER_API_KEY")
                or api_keys.get("openrouter")
                or remote_openrouter_key
            )
            if not key and isinstance(remote_config, dict):
                candidate = remote_config.get("openrouter_api_key")
                if isinstance(candidate, str) and candidate.strip():
                    key = candidate.strip()
            set_runtime_api_key(key)
            try:
                planner = OpenRouterPlanner(api_key=key)
                return planner, "maverick"
            except PlannerUnavailable as exc:
                print(f"OpenRouter planlayıcısı devre dışı: {exc}")
    set_runtime_api_key(None)
    return None, ""
from assistant.ui.components import VoiceWakeOverlay, VoiceWakeOverlayUnavailable
from assistant.ui.status_popup import StatusPopup, StatusPopupUnavailable

DEFAULT_WAKE_WORD = "harman"
CONVERSATION_TIMEOUT = 20.0
WAKE_WORD_DOMAIN = "voice.wake"
WAKE_WORD_KEY = "wake_words"

CHEERFUL_WORDS = {"harika", "süper", "mutluyum", "şahane", "teşekkür"}
SAD_WORDS = {"üzgün", "mutsuz", "kötü", "canım sıkkın", "moralim bozuk"}
ANGRY_WORDS = {"çabuk", "hemen", "sinirliyim", "öfkeliyim", "neden"}
HUMOR_WORDS = {"şaka", "espri", "guldur", "komik"}

POSITIVE_REPLIES = {"evet", "olur", "lütfen", "tabii", "tekrar", "dene", "tamam", "başla"}
NEGATIVE_REPLIES = {"hayır", "yok", "gerek", "istemem", "boşver", "hayir", "dur"}
def _detect_emotion(text: str) -> str:
    lowered = text.lower()
    if any(word in lowered for word in SAD_WORDS):
        return "empathetic"
    if any(word in lowered for word in ANGRY_WORDS):
        return "assertive"
    if any(word in lowered for word in HUMOR_WORDS):
        return "humorous"
    if any(word in lowered for word in CHEERFUL_WORDS) or "nasılsın" in lowered:
        return "cheerful"
    return "neutral"


def _style_reply(base: str, emotion: str) -> str:
    if not base:
        return base
    if emotion == "cheerful":
        return random.choice(
            [
                f"😊 {base}",
                f"Enerjim yüksek, {base.lower()}",
            ]
        )
    if emotion == "humorous":
        return random.choice(
            [
                f"😄 Küçük bir espriyle: {base}",
                f"Şakacı moddayım, {base}",
            ]
        )
    if emotion == "assertive":
        return random.choice(
            [
                f"🔧 Komut moduna geçiyorum: {base}",
                f"Net ve kararlı: {base}",
            ]
        )
    if emotion == "empathetic":
        return random.choice(
            [
                f"💛 Anlıyorum, {base}",
                f"Duygularını anlıyorum; {base}",
            ]
        )
    return base


def _is_positive_reply(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in POSITIVE_REPLIES)


def _is_negative_reply(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in NEGATIVE_REPLIES)


def _normalize_token(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.casefold()


def _format_wake_words(words: Sequence[str]) -> str:
    cleaned = [word.strip() for word in words if word and word.strip()]
    if not cleaned:
        cleaned = [DEFAULT_WAKE_WORD]
    quoted = [f"'{word.strip().capitalize()}'" for word in cleaned]
    if len(quoted) == 1:
        return quoted[0]
    return ", ".join(quoted[:-1]) + f" veya {quoted[-1]}"


def _load_wake_words(store: Any) -> List[str]:
    words: List[str] = []
    if store is not None and hasattr(store, "recall"):
        record = store.recall(WAKE_WORD_DOMAIN, WAKE_WORD_KEY)  # type: ignore[call-arg]
        if isinstance(record, dict):
            raw = record.get("words")
            if isinstance(raw, list):
                for item in raw:
                    if isinstance(item, str) and item.strip():
                        words.append(item.strip())
    if not words:
        words = [DEFAULT_WAKE_WORD]
    return words


def _store_wake_words(store: Any, words: Sequence[str]) -> None:
    if store is None or not hasattr(store, "remember"):
        return
    unique: List[str] = []
    seen: Set[str] = set()
    for word in words:
        normalized = _normalize_token(word)
        if normalized in seen or not word.strip():
            continue
        seen.add(normalized)
        unique.append(word)
    store.remember(WAKE_WORD_DOMAIN, WAKE_WORD_KEY, {"words": unique})  # type: ignore[attr-defined]


def _strip_wake_word(text: str, wake_words: Sequence[str]) -> Tuple[str, bool]:
    for wake in wake_words:
        pattern = re.compile(rf"\b{re.escape(wake)}\b", re.IGNORECASE)
        match = pattern.search(text)
        if match:
            remainder = text[match.end() :].lstrip(" ,:;!?\t")
            return remainder or "", True

    for token in re.finditer(r"[\w'çğıöşüİÇĞÖŞÜ]+", text, re.UNICODE):
        piece = token.group()
        for wake in wake_words:
            ratio = difflib.SequenceMatcher(None, _normalize_token(piece), _normalize_token(wake)).ratio()
            if ratio >= 0.75:
                remainder = text[token.end() :].lstrip(" ,:;!?\t")
                return remainder or "", True
    return text, False


_WAKE_CHANGE_PATTERNS: Sequence[re.Pattern[str]] = (
    re.compile(r"artık sana (?P<name>[^.?!]+?) diye seslenmek istiyorum", re.IGNORECASE),
    re.compile(r"artık sana (?P<name>[^.?!]+?) diye hitap edeceğim", re.IGNORECASE),
    re.compile(r"artık seni (?P<name>[^.?!]+?) diye çağıracağım", re.IGNORECASE),
)


def _extract_wake_word_change(text: str) -> str:
    for pattern in _WAKE_CHANGE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        candidate = match.group("name")
        if not isinstance(candidate, str):
            continue
        candidate = re.sub(r"[^0-9A-Za-zçğıöşüÇĞİÖŞÜ ]+", "", candidate).strip()
        if not candidate:
            continue
        return candidate.split()[0]
    return ""


def _update_wake_words(words: Sequence[str], new_word: str) -> List[str]:
    normalized_new = _normalize_token(new_word)
    filtered = [word for word in words if _normalize_token(word) != normalized_new]
    return [new_word] + filtered if new_word else list(filtered or words)


def _smalltalk_reply(user_text: str) -> str:
    lowered = user_text.lower()
    if not lowered:
        return "Nasıl yardımcı olabilirim?"
    if "nasılsın" in lowered:
        return "Oldukça iyiyim, birlikte harika işler yapmaya hazırım."
    if "ne haber" in lowered or "naber" in lowered:
        return "Her şey yolunda, seninle çalışmak güzel."
    if "teşekkür" in lowered:
        return "Rica ederim, her zaman buradayım."
    if "seviyorum" in lowered:
        return "Bu beni mutlu etti, teşekkür ederim!"
    if "espri" in lowered or "şaka" in lowered:
        return "Bilgisayarlar şakayı sever: bitler güler, baytlar kahkaha atar!"
    return "Dinliyorum, nasıl yardımcı olabilirim?"


def _compose_reply(
    plan: PlannerResult | None,
    command_feedback: str | None,
    user_text: str,
) -> str:
    planned_text = (plan.say if plan else None) or ""
    pieces = [piece for piece in [planned_text, command_feedback] if piece]
    if pieces:
        base = " ".join(pieces)
    else:
        base = _smalltalk_reply(user_text)
    emotion = _detect_emotion(user_text)
    return _style_reply(base, emotion)


def _handle_memory_request(text: str, memory: ConversationMemory) -> Optional[str]:
    lowered = text.lower().strip()
    if not lowered:
        return None
    if "ne konuştuk" in lowered or "konuşmayı hatırla" in lowered or "hatırlıyor musun" in lowered:
        return memory.summary()
    if "son konuşma" in lowered or "en son ne" in lowered or "ben sana ne" in lowered:
        entries = memory.recent(1)
        if not entries:
            return "Henüz kayıtlı bir konuşmamız yok."
        last = entries[-1]
        durum = "başarılı" if last.success else "başarısız"
        return f"En son {durum} görevde sen '{last.user}' dedin, ben de '{last.assistant}' yanıtını verdim."
    if "geçmiş" in lowered and "konuş" in lowered:
        return memory.summary(limit=3)
    return None


def _ask_retry(
    recognizer: SpeechRecognizer,
    synthesizer: SpeechSynthesizer,
    controller: Optional[VoiceAssistantController] = None,
    prompt: str = "Bu işlemi başaramadım, tekrar denememi ister misin?",
) -> Tuple[bool, Optional[str]]:
    answer: Optional[str] = None
    if controller is not None:
        try:
            answer = controller.speak_with_barge_in(prompt, listen_timeout=12)
        except SpeechEngineUnavailable as exc:
            print(f"Ses sentezinde hata: {exc}")
            print(f"Harman: {prompt}")
        else:
            print(f"Harman: {prompt}")
    else:
        try:
            synthesizer.speak(prompt)
        except SpeechEngineUnavailable as exc:
            print(f"Ses sentezinde hata: {exc}")
            print(f"Harman: {prompt}")
        else:
            print(f"Harman: {prompt}")

    if answer is None:
        try:
            answer = recognizer.listen(timeout=12)
        except SpeechEngineUnavailable:
            return False, None
        except Exception as exc:  # pragma: no cover - runtime guard
            print(f"Dinleme sırasında hata oluştu: {exc}")
            return False, None
    answer = answer.strip()
    if answer:
        print(f"Kullanıcı: {answer}")
    if answer and _is_positive_reply(answer):
        return True, answer
    if answer and _is_negative_reply(answer):
        return False, answer
    return False, answer


def _available_commands(assistant: JarvisAssistant) -> List[str]:
    return [command.name for command in assistant.registry.all()]


def _run_command_sequence(assistant: JarvisAssistant, commands: Sequence[str]) -> Tuple[bool, List[str]]:
    outputs: List[str] = []
    success = True
    for command_text in commands:
        try:
            response = assistant.handle_text(command_text)
        except UnknownCommandError:
            outputs.append(f"Tanımsız komut: {command_text}")
            return False, outputs
        outputs.append(response.text)
        success = success and response.success
        if not response.success:
            break
    return success, outputs


def _attempt_learning(
    user_text: str,
    assistant: JarvisAssistant,
    planner: Optional[object],
) -> Optional[Tuple[bool, str, str]]:
    try:
        learning = getattr(assistant, "learning", None)
        if learning is not None:
            remembered = learning.recall_task(user_text)
            if remembered:
                success, outputs = _run_command_sequence(assistant, remembered)
                if success:
                    feedback = "\n".join(outputs)
                    say = "Hatırladığım çözümü uyguladım."
                    return True, say, feedback

        if planner is None:
            return None

        try:
            learning_plan = planner.learn(user_text, _available_commands(assistant))
        except PlannerUnavailable:
            return None

        commands = learning_plan.commands
        if not commands:
            return False, learning_plan.say or "Komut üretemedim.", learning_plan.notes or ""

        success, outputs = _run_command_sequence(assistant, commands)
        feedback = "\n".join(outputs)
        if success and learning is not None:
            learning.remember_task(user_text, commands, notes=learning_plan.notes)
        say = learning_plan.say or ("Görev tamamlandı." if success else "Komutlar uygulanamadı.")
        return success, say, feedback
    except Exception as exc:  # pragma: no cover - runtime guard
        print(f"[HATA] Öğrenme döngüsü beklenmeyen hata verdi: {exc}")
        traceback.print_exc()
        return False, "Öğrenme sırasında bir hata oluştu.", ""


def run_voice_assistant() -> int:
    local_settings = _load_local_settings()
    manager = LicenseManager(settings=local_settings)
    license_state = manager.ensure()
    set_voice_mode_active(True)
    _print_gpu_status()
    print("✅ Sesli Asistan Başarıyla Başlatıldı")
    engine: SelfImprovementEngine | None = None
    maintenance_mode_active = False
    announcement_text: Optional[str] = None
    announcement_version: Optional[str] = None
    announcement_delivered = True
    try:
        context = AssistantContext()
        context.enable("speech.recognition")
        context.enable("speech.synthesis")
        context.enable("system.windows")
        context.enable("system.apps")
        context.enable("system.files")
        context.enable("productivity.excel")
        context.enable("internet.browser")
        context.enable("internet.spotify")
        context.enable("system.input")

        assistant = JarvisAssistant(context=context)
        conversation_memory = ConversationMemory(assistant.knowledge)
        recognizer = SpeechRecognizer()
        synthesizer = SpeechSynthesizer(
            voice_tone=assistant.get_voice_tone(),
            voice_language=os.getenv("HARMAN_VOICE_LANGUAGE", "tr"),
        )
        assistant.on_voice_tone_change = synthesizer.set_voice_tone
        controller = VoiceAssistantController(synthesizer, recognizer)

        popup: StatusPopup | None = None
        wake_overlay: VoiceWakeOverlay | None = None

        def _set_status(message: Optional[str], *, tone: str = "default") -> None:
            if popup is None:
                return
            if message:
                popup.show(message, tone=tone)
            else:
                popup.hide()

        def _speak_only(message: str) -> None:
            if not message:
                return
            try:
                controller.player.speak(message)
                controller.player.wait_until_complete()
            except SpeechEngineUnavailable as exc:
                print(f"Ses sentezi devreye alınamadı: {exc}")
                print(f"Harman: {message}")
            except Exception as exc:  # pragma: no cover - runtime guard
                print(f"[UYARI] Hata mesajı okunamadı: {exc}")
                print(f"Harman: {message}")

        try:
            wake_overlay = VoiceWakeOverlay()
        except VoiceWakeOverlayUnavailable as exc:
            print(f"[UYARI] Uyandırma katmanı devre dışı: {exc}")
            wake_overlay = None

        try:
            popup = StatusPopup()
            _set_status("Harman hazırlanıyor…", tone="boot")
        except StatusPopupUnavailable as exc:
            print(f"[UYARI] Durum penceresi devre dışı: {exc}")
            popup = None

        engine = SelfImprovementEngine()
        engine.run_background()

        knowledge_store = getattr(assistant, "knowledge", None)
        wake_words = _load_wake_words(knowledge_store)
        exit_hint = wake_words[0].strip().capitalize() if wake_words else DEFAULT_WAKE_WORD.capitalize()
        wake_prompt = _format_wake_words(wake_words)
        conversation_active = False
        last_interaction = 0.0
        overlay_listening = False

        api_keys = _load_local_api_keys()
        remote_config = _fetch_remote_config(manager, license_state)
        if isinstance(remote_config, dict):
            remote_license_url = remote_config.get("license_server_url")
            if isinstance(remote_license_url, str) and remote_license_url.strip():
                manager.override_server_url(remote_license_url.strip())
        policy_state = _apply_remote_policies(assistant, remote_config)
        maintenance_mode_active = bool(policy_state.get("maintenance"))
        announcement_text = policy_state.get("announcement")
        announcement_version = policy_state.get("updated_at")
        announcement_delivered = False if announcement_text else True
        planner_preference = "maverick"
        if isinstance(remote_config, dict):
            pref = remote_config.get("planner_provider")
            if isinstance(pref, str) and pref.strip():
                planner_preference = pref.strip().lower()
        planner, planner_provider_name = _create_planner(planner_preference, api_keys, remote_config)

        if len(wake_words) == 1:
            greeting = f"Merhaba, ben Harman. Sadece {wake_prompt} diyerek beni uyandırabilirsin."
        else:
            greeting = f"Merhaba, ben Harman. {wake_prompt} diyerek beni uyandırabilirsin."
        pending_inputs: Deque[str] = deque()

        def _handle_command_exception(
            exc: Exception,
            user_command: str,
            attempted_command: Optional[str],
        ) -> Tuple[bool, Optional[str], str, bool]:
            messages = _error_message_bundle(context.language)
            _speak_only(messages["start"])
            stack_trace = traceback.format_exc()
            learning_result = _attempt_learning(user_command, assistant, planner)
            auto_fix_attempted = learning_result is not None
            success = False
            say_text: Optional[str] = None
            feedback_text: Optional[str] = None
            if learning_result is not None:
                success, say_text, feedback_text = learning_result
            if success:
                _speak_only(messages["success"])
                combined_feedback = feedback_text or messages["success"]
            else:
                _speak_only(messages["failure"])
                combined_feedback = f"{messages['failure']} {messages['report']}".strip()
            payload = {
                "command": user_command,
                "attempted_command": attempted_command or "",
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "stack_trace": stack_trace,
                "auto_fix_attempted": auto_fix_attempted,
                "auto_fix_success": success,
                "planner_provider": planner_provider_name,
                "assistant_language": context.language,
            }
            if feedback_text:
                payload["auto_fix_feedback"] = feedback_text
            payload["user_feedback"] = combined_feedback
            _post_developer_event(manager, license_state, "assistant.command_error", payload)
            return success, say_text, combined_feedback, auto_fix_attempted

        def _enqueue_input(text: Optional[str]) -> None:
            if not text:
                return
            stripped = text.strip()
            if not stripped:
                return
            print(f"Kullanıcı: {stripped}")
            pending_inputs.appendleft(stripped)
            if engine is not None:
                engine.record_feedback(stripped)

        def _speak_and_capture(
            message: str,
            *,
            timeout: int = 20,
            critical: bool = False,
        ) -> Optional[str]:
            _set_status("Yanıt veriyor…", tone="speaking")
            overlay_engaged = wake_overlay is not None
            if overlay_engaged:
                try:
                    wake_overlay.set_speaking(True)  # type: ignore[union-attr]
                except Exception:
                    overlay_engaged = False
            try:
                captured = controller.speak_with_barge_in(message, listen_timeout=timeout)
            except SpeechEngineUnavailable as exc:
                _set_status("Harman sizi dinliyor", tone="listening")
                if overlay_engaged:
                    try:
                        wake_overlay.set_speaking(False)  # type: ignore[union-attr]
                    except Exception:
                        pass
                if critical:
                    raise
                print(f"Ses sentezi devreye alınamadı: {exc}")
                print(f"Harman: {message}")
                return None
            except Exception:
                if overlay_engaged:
                    try:
                        wake_overlay.set_speaking(False)  # type: ignore[union-attr]
                    except Exception:
                        pass
                raise
            else:
                print(f"Harman: {message}")
                _enqueue_input(captured)
                if captured:
                    _set_status("Cevabınızı bekliyorum…", tone="waiting")
                else:
                    _set_status("Harman sizi dinliyor", tone="listening")
            finally:
                if overlay_engaged:
                    try:
                        wake_overlay.set_speaking(False)  # type: ignore[union-attr]
                    except Exception:
                        pass
            return captured

        if maintenance_mode_active:
            _set_status("Bakım modu etkin", tone="waiting")
            notice = "Harman şu anda geliştirici bakımı nedeniyle kullanılamıyor. Lütfen daha sonra tekrar deneyin."
            try:
                _speak_and_capture(notice, timeout=6, critical=True)
            except SpeechEngineUnavailable:
                print(f"Harman: {notice}")
            return 0

        try:
            captured = _speak_and_capture(greeting, timeout=8, critical=True)
        except SpeechEngineUnavailable as exc:
            if engine is not None:
                engine.record_failure("recognition_issue", "TTS başlangıç hatası", {"error": str(exc)})
            print(f"Ses sentezi devreye alınamadı: {exc}")
            print(f"Harman: {greeting}")
            return 1

        print(greeting)
        print(f"Dinleme başlatıldı. Çıkmak için Ctrl+C veya '{exit_hint} çıkış' deyin.")

        if announcement_text and not announcement_delivered:
            info_message = f"Geliştirici duyurusu: {announcement_text}"
            _speak_and_capture(info_message, timeout=10)
            print(info_message)
            announcement_delivered = True

        while True:
            try:
                if not pending_inputs:
                    _set_status("Harman sizi dinliyor", tone="listening")
                if pending_inputs:
                    heard = pending_inputs.popleft()
                    from_queue = True
                else:
                    heard = recognizer.listen(timeout=20)
                    from_queue = False
            except SpeechEngineUnavailable as exc:
                if engine is not None:
                    engine.record_failure("recognition_issue", "Mikrofon erişimi sağlanamadı", {"error": str(exc)})
                print(f"Mikrofon erişimi sağlanamadı: {exc}")
                return 1
            except Exception as exc:  # pragma: no cover - runtime guard
                if engine is not None:
                    engine.record_failure("recognition_issue", "Dinleme hatası", {"error": str(exc)})
                print(f"Dinleme sırasında hata oluştu: {exc}")
                time.sleep(1.0)
                continue

            now = time.time()
            if conversation_active and now - last_interaction > CONVERSATION_TIMEOUT:
                conversation_active = False
                if wake_overlay is not None and overlay_listening:
                    wake_overlay.set_listening(False)
                    overlay_listening = False

            heard = heard.strip()
            if not heard:
                continue
            if not from_queue:
                print(f"Kullanıcı: {heard}")

            command_text, activated = _strip_wake_word(heard, wake_words)
            if activated:
                conversation_active = True
                last_interaction = now
                if wake_overlay is not None:
                    wake_overlay.on_wake_detected()
                    if not overlay_listening:
                        wake_overlay.set_listening(True)
                        overlay_listening = True
            elif conversation_active:
                command_text = heard
                if wake_overlay is not None and not overlay_listening:
                    wake_overlay.set_listening(True)
                    overlay_listening = True
            else:
                if wake_overlay is not None and overlay_listening:
                    wake_overlay.set_listening(False)
                    overlay_listening = False
                continue

            if not command_text:
                acknowledgement = _style_reply("Evet, dinliyorum.", _detect_emotion(heard))
                _speak_and_capture(acknowledgement)
                last_interaction = time.time()
                continue

            wake_update = _extract_wake_word_change(command_text)
            if wake_update:
                wake_update = wake_update.strip()
                if wake_update:
                    wake_words = _update_wake_words(wake_words, wake_update)
                    _store_wake_words(knowledge_store, wake_words)
                    wake_prompt = _format_wake_words(wake_words)
                    exit_hint = wake_words[0].strip().capitalize() if wake_words else DEFAULT_WAKE_WORD.capitalize()
                    acknowledgement = _style_reply(
                        f"Artık {wake_prompt} diyerek beni çağırabilirsin.",
                        _detect_emotion(command_text),
                    )
                    _speak_and_capture(acknowledgement)
                    print(f"[BILGI] Güncel uyandırma kelimeleri: {wake_prompt}")
                    last_interaction = time.time()
                    conversation_active = True
                    continue

            lowered_command = command_text.lower()
            if lowered_command in {"", "çık", "çıkış", "kapat", "görüşürüz"}:
                farewell = "Görüşmek üzere!"
                _speak_and_capture(farewell)
                return 0

            plan: PlannerResult | None = None
            command_feedback: str | None = None
            response_success = True
            executed_command: Optional[str] = None
            skip_retry_prompt = False
            auto_fix_plan: Optional[PlannerResult] = None

            _set_status("Düşünüyor…", tone="thinking")

            memory_reply = _handle_memory_request(command_text, conversation_memory)
            if memory_reply is not None:
                plan = PlannerResult(say=memory_reply)
            else:
                if planner is None:
                    refreshed_config = _fetch_remote_config(manager, license_state)
                    if refreshed_config:
                        remote_config = refreshed_config
                        remote_license_url = remote_config.get("license_server_url")
                        if isinstance(remote_license_url, str) and remote_license_url.strip():
                            manager.override_server_url(remote_license_url.strip())
                        previous_announcement = announcement_text
                        previous_version = announcement_version
                        policy_state = _apply_remote_policies(assistant, remote_config)
                        maintenance_mode_active = bool(policy_state.get("maintenance"))
                        announcement_text = policy_state.get("announcement")
                        announcement_version = policy_state.get("updated_at")
                        if maintenance_mode_active:
                            _set_status("Bakım modu etkin", tone="waiting")
                            notice = "Harman geliştirici bakımı nedeniyle geçici olarak durduruldu."
                            _speak_and_capture(notice, timeout=6)
                            return 0
                        if (
                            announcement_text
                            and (
                                not announcement_delivered
                                or announcement_text != previous_announcement
                                or announcement_version != previous_version
                            )
                        ):
                            announcement_delivered = False
                    planner, planner_provider_name = _create_planner(
                        planner_preference,
                        api_keys,
                        remote_config,
                    )

                if planner is not None:
                    try:
                        _set_status("Araştırıyor…", tone="research")
                        plan = planner.plan(command_text)
                    except PlannerUnavailable as exc:
                        provider_label = "Gemini" if planner_provider_name == "gemini" else "OpenRouter"
                        print(f"{provider_label} planlayıcısı pasif hale getirildi: {exc}")
                        planner = None
                        planner_provider_name = ""
                if plan is None and planner is None:
                    _set_status("İşlem uygulanıyor…", tone="working")
                    try:
                        response = assistant.handle_text(command_text)
                    except UnknownCommandError:
                        command_feedback = None
                        response_success = False
                    except Exception as exc:
                        skip_retry_prompt = True
                        result_success, auto_say, combined_feedback, _ = _handle_command_exception(
                            exc,
                            command_text,
                            command_text,
                        )
                        response_success = result_success
                        command_feedback = combined_feedback
                        executed_command = command_text
                        if auto_say:
                            auto_fix_plan = PlannerResult(auto_say, command_text)
                    else:
                        command_feedback = response.text
                        response_success = response.success
                        executed_command = response.command
                elif plan is not None and plan.command:
                    executed_command = plan.command
                    _set_status("İşlem uygulanıyor…", tone="working")
                    try:
                        response = assistant.handle_text(plan.command)
                    except UnknownCommandError:
                        command_feedback = None
                        response_success = False
                    except Exception as exc:
                        skip_retry_prompt = True
                        result_success, auto_say, combined_feedback, _ = _handle_command_exception(
                            exc,
                            command_text,
                            plan.command,
                        )
                        response_success = result_success
                        command_feedback = combined_feedback
                        if auto_say:
                            auto_fix_plan = PlannerResult(auto_say, plan.command)
                    else:
                        command_feedback = response.text
                        response_success = response.success

            if auto_fix_plan is not None:
                plan = auto_fix_plan

            if memory_reply is None and not response_success and not skip_retry_prompt:
                _set_status("Cevabınızı bekliyorum…", tone="waiting")
                retry, retry_answer = _ask_retry(recognizer, synthesizer, controller)
                last_interaction = time.time()
                conversation_active = True
                if retry:
                    _set_status("Araştırıyor…", tone="research")
                    learning_result = _attempt_learning(command_text, assistant, planner)
                    if learning_result is not None:
                        learned_success, learned_say, learned_feedback = learning_result
                        if learned_feedback:
                            command_feedback = (
                                f"{command_feedback}\n{learned_feedback}" if command_feedback else learned_feedback
                            )
                        if learned_say:
                            plan = PlannerResult(say=learned_say, command=(plan.command if plan else None))
                        response_success = learned_success
                else:
                    if retry_answer:
                        command_feedback = command_feedback or "Görevi daha sonra tekrar deneyebiliriz."

            if command_feedback is None and (plan is None or not plan.say):
                command_feedback = _smalltalk_reply(command_text)

            if engine is not None:
                if response_success:
                    engine.record_success(
                        command_text,
                        {"category": "command_execution", "command": executed_command or (plan.command if plan else "")},
                    )
                else:
                    engine.record_failure(
                        "command_execution",
                        command_text,
                        {
                            "feedback": command_feedback or "",
                            "command": executed_command or (plan.command if plan else ""),
                        },
                    )

            reply = _compose_reply(plan, command_feedback, command_text)
            _speak_and_capture(reply)
            metadata = {
                "status": "success" if response_success else "failed",
                "wake_word": "true" if activated else "false",
            }
            if plan and plan.command:
                metadata["plan_command"] = plan.command
            if executed_command:
                metadata["executed_command"] = executed_command
            if command_feedback:
                metadata["feedback"] = command_feedback[:200]
            conversation_memory.remember(
                user_text=command_text or heard,
                assistant_text=reply,
                success=response_success,
                metadata=metadata,
            )
            if announcement_text and not announcement_delivered:
                info_message = f"Geliştirici duyurusu: {announcement_text}"
                _speak_and_capture(info_message, timeout=10)
                print(info_message)
                announcement_delivered = True
            last_interaction = time.time()
            conversation_active = True
            if wake_overlay is not None and not overlay_listening:
                wake_overlay.set_listening(True)
                overlay_listening = True
    finally:
        set_voice_mode_active(False)
        if engine is not None:
            engine.shutdown()
        if popup is not None:
            try:
                popup.hide()
            except Exception:
                pass
            popup.stop()
        if wake_overlay is not None:
            try:
                wake_overlay.hide_immediately()
            except Exception:
                pass
            wake_overlay.destroy()


def main() -> int:
    try:
        return run_voice_assistant()
    except KeyboardInterrupt:
        print("\nSesli asistan kapatılıyor…")
        return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

