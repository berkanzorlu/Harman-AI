"""Voice-first entry point for the Harman AI assistant."""

from __future__ import annotations

import os
import random
import sys
import time
from typing import Tuple

from assistant.ai import GeminiPlanner, PlannerResult, PlannerUnavailable
from assistant.core.assistant import JarvisAssistant, UnknownCommandError
from assistant.core.context import AssistantContext
from assistant.speech.speech import SpeechEngineUnavailable, SpeechRecognizer, SpeechSynthesizer

WAKE_WORDS = ("harman",)

CHEERFUL_WORDS = {"harika", "süper", "mutluyum", "şahane", "teşekkür"}
SAD_WORDS = {"üzgün", "mutsuz", "kötü", "canım sıkkın", "moralim bozuk"}
ANGRY_WORDS = {"çabuk", "hemen", "sinirliyim", "öfkeliyim", "neden"}
HUMOR_WORDS = {"şaka", "espri", "guldur", "komik"}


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


def _strip_wake_word(text: str) -> Tuple[str, bool]:
    lowered = text.lower()
    for wake in WAKE_WORDS:
        index = lowered.find(wake)
        if index >= 0:
            remainder = text[index + len(wake) :].lstrip(" ,:;!?\t")
            return remainder or "", True
    return text, False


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


def run_voice_assistant() -> int:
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
    recognizer = SpeechRecognizer()
    synthesizer = SpeechSynthesizer(
        elevenlabs_api_key=os.getenv("ELEVENLABS_API_KEY"),
        elevenlabs_voice=os.getenv("ELEVENLABS_VOICE") or None,
        elevenlabs_voice_id=os.getenv("ELEVENLABS_VOICE_ID") or None,
        elevenlabs_language=os.getenv("ELEVENLABS_LANGUAGE", "tr"),
    )

    planner: GeminiPlanner | None
    try:
        planner = GeminiPlanner(api_key=os.getenv("GEMINI_API_KEY"))
    except PlannerUnavailable as exc:
        print(f"Gemini planlayıcısı devre dışı: {exc}")
        planner = None

    greeting = "Merhaba, ben Harman. Sadece 'Harman' diyerek beni uyandırabilirsin."
    try:
        synthesizer.speak(greeting)
    except SpeechEngineUnavailable as exc:
        print(f"Ses sentezi devreye alınamadı: {exc}")
        return 1

    print(greeting)
    print("Dinleme başlatıldı. Çıkmak için Ctrl+C veya 'Harman çıkış' deyin.")

    while True:
        try:
            heard = recognizer.listen(timeout=20)
        except SpeechEngineUnavailable as exc:
            print(f"Mikrofon erişimi sağlanamadı: {exc}")
            return 1
        except Exception as exc:  # pragma: no cover - runtime guard
            print(f"Dinleme sırasında hata oluştu: {exc}")
            time.sleep(1.0)
            continue

        heard = heard.strip()
        if not heard:
            continue
        print(f"Kullanıcı: {heard}")

        command_text, activated = _strip_wake_word(heard)
        if not activated:
            continue

        if not command_text:
            acknowledgement = _style_reply("Evet, dinliyorum.", _detect_emotion(heard))
            synthesizer.speak(acknowledgement)
            print(f"Harman: {acknowledgement}")
            continue

        lowered_command = command_text.lower()
        if lowered_command in {"", "çık", "çıkış", "kapat", "görüşürüz"}:
            farewell = "Görüşmek üzere!"
            synthesizer.speak(farewell)
            print(f"Harman: {farewell}")
            return 0

        plan: PlannerResult | None = None
        command_feedback: str | None = None

        if planner is not None:
            try:
                plan = planner.plan(command_text)
            except PlannerUnavailable as exc:
                print(f"Gemini planlayıcısı pasif hale getirildi: {exc}")
                planner = None
        if plan is None and planner is None:
            try:
                response = assistant.handle_text(command_text)
                command_feedback = response.text
            except UnknownCommandError:
                command_feedback = None
        elif plan is not None and plan.command:
            try:
                response = assistant.handle_text(plan.command)
                command_feedback = response.text
            except UnknownCommandError:
                command_feedback = None

        if command_feedback is None and (plan is None or not plan.say):
            command_feedback = _smalltalk_reply(command_text)

        reply = _compose_reply(plan, command_feedback, command_text)
        try:
            synthesizer.speak(reply)
        except SpeechEngineUnavailable as exc:
            print(f"Ses sentezinde hata: {exc}")
            return 1
        print(f"Harman: {reply}")


def main() -> int:
    try:
        return run_voice_assistant()
    except KeyboardInterrupt:
        print("\nSesli asistan kapatılıyor…")
        return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

