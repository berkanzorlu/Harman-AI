"""Speech to text and text to speech wrappers."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

try:  # pragma: no cover - optional dependency
    import pyttsx3
except ImportError:  # pragma: no cover - optional dependency
    pyttsx3 = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import speech_recognition as sr
except ImportError:  # pragma: no cover - optional dependency
    sr = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from elevenlabs import generate as eleven_generate, play as eleven_play, set_api_key as eleven_set_api_key
except ImportError:  # pragma: no cover - optional dependency
    eleven_generate = None  # type: ignore
    eleven_play = None  # type: ignore
    eleven_set_api_key = None  # type: ignore


LOGGER = logging.getLogger(__name__)

class SpeechEngineUnavailable(RuntimeError):
    """Raised when the required speech library is not installed."""


@dataclass
class SpeechSynthesizer:
    voice: Optional[str] = None
    rate: Optional[int] = None
    elevenlabs_api_key: Optional[str] = None
    elevenlabs_voice: str = "Rachel"
    elevenlabs_model: str = "eleven_multilingual_v2"
    _elevenlabs_ready: bool = field(default=False, init=False, repr=False)

    def speak(self, text: str) -> None:
        if not text:
            return
        if self._ensure_elevenlabs():
            if self._speak_with_elevenlabs(text):
                return
        if pyttsx3 is None:
            raise SpeechEngineUnavailable("pyttsx3 kütüphanesi eksik. `pip install pyttsx3` komutunu çalıştırın.")
        engine = pyttsx3.init()
        if self.voice is not None:
            engine.setProperty("voice", self.voice)
        if self.rate is not None:
            engine.setProperty("rate", self.rate)
        engine.say(text)
        engine.runAndWait()

    def _ensure_elevenlabs(self) -> bool:
        if self._elevenlabs_ready:
            return True
        if not self.elevenlabs_api_key:
            return False
        if eleven_generate is None or eleven_play is None or eleven_set_api_key is None:
            LOGGER.debug("ElevenLabs modülü yüklü değil, pyttsx3 ile devam ediliyor.")
            return False
        try:
            eleven_set_api_key(self.elevenlabs_api_key)
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("ElevenLabs API anahtarı yapılandırılamadı: %s", exc)
            return False
        self._elevenlabs_ready = True
        return True

    def _speak_with_elevenlabs(self, text: str) -> bool:
        if not self._elevenlabs_ready:
            return False
        try:
            audio = eleven_generate(text=text, voice=self.elevenlabs_voice, model=self.elevenlabs_model)
            eleven_play(audio)
            return True
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("ElevenLabs üzerinden ses üretimi başarısız oldu: %s", exc)
            return False


@dataclass
class SpeechRecognizer:
    energy_threshold: int = 300
    pause_threshold: float = 0.8

    def listen(self, timeout: Optional[int] = None) -> str:
        if sr is None:
            raise SpeechEngineUnavailable(
                "speech_recognition kütüphanesi eksik. `pip install SpeechRecognition` komutunu çalıştırın."
            )
        recognizer = sr.Recognizer()
        recognizer.energy_threshold = self.energy_threshold
        recognizer.pause_threshold = self.pause_threshold
        with sr.Microphone() as source:
            audio = recognizer.listen(source, timeout=timeout)
        return recognizer.recognize_google(audio, language="tr-TR")


__all__ = ["SpeechSynthesizer", "SpeechRecognizer", "SpeechEngineUnavailable"]

