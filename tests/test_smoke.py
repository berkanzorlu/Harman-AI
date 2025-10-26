"""
Author: Harman AI Codex Team
Purpose: Basic smoke tests ensuring modules import successfully.
TODOs:
    - Expand coverage with real functionality tests.
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_import_core_modules() -> None:
    import core.orchestrator  # noqa: F401
    import core.task_planner  # noqa: F401
    import core.llm_interface  # noqa: F401


def test_import_subsystems() -> None:
    import automation.input_controller  # noqa: F401
    import speech.stt  # noqa: F401
    import video.capture  # noqa: F401
    import memory.vector_store  # noqa: F401
    import learning.experience_log  # noqa: F401
    import security.auth_gate  # noqa: F401


def test_voice_assistant_process_text() -> None:
    from core.orchestrator import bootstrap_demo_orchestrator
    from core.voice_assistant import VoiceAssistant
    from speech.tts import TextToSpeech

    orchestrator = bootstrap_demo_orchestrator()
    voice = VoiceAssistant(
        orchestrator=orchestrator,
        tts=TextToSpeech(enable_audio=False),
    )

    payload = voice.process_text("Merhaba")
    assert payload is not None
    assert "response" in payload
