"""Speech to text and text to speech wrappers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

try:  # pragma: no cover - optional dependency
    import pyttsx3
except ImportError:  # pragma: no cover - optional dependency
    pyttsx3 = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import speech_recognition as sr
except ImportError:  # pragma: no cover - optional dependency
    sr = None  # type: ignore


class SpeechEngineUnavailable(RuntimeError):
    """Raised when the required speech library is not installed."""


@dataclass
class SpeechSynthesizer:
    voice: Optional[str] = None
    rate: Optional[int] = None

    def speak(self, text: str) -> None:
        if pyttsx3 is None:
            raise SpeechEngineUnavailable("pyttsx3 kütüphanesi eksik. `pip install pyttsx3` komutunu çalıştırın.")
        engine = pyttsx3.init()
        if self.voice is not None:
            engine.setProperty("voice", self.voice)
        if self.rate is not None:
            engine.setProperty("rate", self.rate)
        engine.say(text)
        engine.runAndWait()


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

