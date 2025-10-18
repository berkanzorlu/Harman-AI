"""Voice-first entry point for the Harman AI assistant."""

from __future__ import annotations

import os
import sys
import time
from typing import Tuple

from assistant.ai import GeminiPlanner, PlannerResult, PlannerUnavailable
from assistant.core.assistant import JarvisAssistant, UnknownCommandError
from assistant.core.context import AssistantContext
from assistant.speech.speech import SpeechEngineUnavailable, SpeechRecognizer, SpeechSynthesizer

WAKE_WORDS = ("harman",)


def _strip_wake_word(text: str) -> Tuple[str, bool]:
    lowered = text.lower()
    for wake in WAKE_WORDS:
        index = lowered.find(wake)
        if index >= 0:
            remainder = text[index + len(wake) :].lstrip(" ,:;!?\t")
            return remainder or "", True
    return text, False


def _compose_reply(plan: PlannerResult | None, command_feedback: str | None) -> str:
    planned_text = (plan.say if plan else None) or ""
    pieces = [piece for piece in [planned_text, command_feedback] if piece]
    return " ".join(pieces) if pieces else "Hazırım."


def run_voice_assistant() -> int:
    context = AssistantContext()
    context.enable("speech.recognition")
    context.enable("speech.synthesis")
    context.enable("system.windows")
    context.enable("system.apps")
    context.enable("system.files")
    context.enable("productivity.excel")
    context.enable("internet.browser")

    assistant = JarvisAssistant(context=context)
    recognizer = SpeechRecognizer()
    synthesizer = SpeechSynthesizer(
        elevenlabs_api_key=os.getenv("ELEVENLABS_API_KEY"),
        elevenlabs_voice=os.getenv("ELEVENLABS_VOICE") or None,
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

        if command_text.lower() in {"", "çık", "çıkış", "kapat", "görüşürüz"}:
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
                command_feedback = "Bu komutu anlayamadım."
        elif plan is not None and plan.command:
            try:
                response = assistant.handle_text(plan.command)
                command_feedback = response.text
            except UnknownCommandError:
                command_feedback = "İstediğin komutu çalıştırmakta zorlandım."

        reply = _compose_reply(plan, command_feedback)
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

