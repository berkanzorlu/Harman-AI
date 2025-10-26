"""High-level orchestration helpers for the voice assistant."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from audio import MicVADMonitor, TTSAudioPlayer, VADUnavailable
from assistant.speech.speech import (
    SpeechEngineUnavailable,
    SpeechRecognizer,
    SpeechSynthesizer,
)

LOGGER = logging.getLogger(__name__)


def _load_default_vad_settings() -> dict[str, Any]:
    settings_path = Path(__file__).resolve().parent / "config" / "settings.json"
    try:
        with settings_path.open("r", encoding="utf-8") as handle:
            settings = json.load(handle)
    except Exception:
        return {}
    audio_cfg = settings.get("audio", {}) if isinstance(settings, dict) else {}
    vad_cfg = audio_cfg.get("vad", {}) if isinstance(audio_cfg, dict) else {}
    return vad_cfg if isinstance(vad_cfg, dict) else {}


class VoiceAssistantController:
    """Coordinates TTS playback and barge-in aware listening."""

    def __init__(
        self,
        synthesizer: SpeechSynthesizer,
        recognizer: SpeechRecognizer,
        *,
        vad_settings: Optional[dict[str, Any]] = None,
    ) -> None:
        self.synthesizer = synthesizer
        self.recognizer = recognizer
        self.player = TTSAudioPlayer(synthesizer)
        self._vad_settings = vad_settings or _load_default_vad_settings()
        self._vad_enabled = MicVADMonitor.is_supported()

    def speak_with_barge_in(
        self,
        text: str,
        *,
        listen_timeout: Optional[int] = 20,
    ) -> Optional[str]:
        """Speak ``text`` and stop immediately if the user begins speaking."""

        if not text:
            return None

        monitor: Optional[MicVADMonitor] = None
        interrupt_detected = False

        def _handle_speech() -> None:
            nonlocal interrupt_detected
            if interrupt_detected:
                return
            interrupt_detected = True
            self.player.stop()

        if self._vad_enabled:
            try:
                monitor = MicVADMonitor(
                    _handle_speech,
                    rate=int(self._vad_settings.get("sample_rate", 16_000)),
                    frame_ms=int(self._vad_settings.get("frame_ms", 20)),
                    min_speech_ms=int(self._vad_settings.get("min_speech_duration_ms", 120)),
                    vad_mode=int(self._vad_settings.get("mode", 2)),
                )
                monitor.start()
            except (VADUnavailable, Exception) as exc:  # pragma: no cover - runtime guard
                LOGGER.debug("VAD devreye alınamadı: %s", exc)
                monitor = None

        try:
            self.player.speak(text)
            self.player.wait_until_complete()
        finally:
            if monitor is not None:
                monitor.stop()

        error = self.player.last_error
        if error:
            if isinstance(error, SpeechEngineUnavailable):
                raise error
            raise RuntimeError("TTS oynatımı tamamlanamadı") from error

        if interrupt_detected:
            try:
                heard = self.recognizer.listen(timeout=listen_timeout)
            except SpeechEngineUnavailable as exc:
                LOGGER.warning("Barge-in sonrası dinleme başlatılamadı: %s", exc)
                return ""
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.warning("Barge-in sonrası dinleme sırasında hata: %s", exc)
                return ""
            return heard.strip()
        return None

    def stop(self) -> None:
        """Stop any ongoing speech playback."""

        self.player.stop()


__all__ = ["VoiceAssistantController"]
