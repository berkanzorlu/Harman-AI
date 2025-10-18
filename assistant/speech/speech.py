"""Speech to text and text to speech wrappers."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Iterable, Optional

try:  # pragma: no cover - optional dependency
    import pyttsx3
except ImportError:  # pragma: no cover - optional dependency
    pyttsx3 = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import speech_recognition as sr
except ImportError:  # pragma: no cover - optional dependency
    sr = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import pyaudio
except ImportError:  # pragma: no cover - optional dependency
    pyaudio = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import requests
except ImportError:  # pragma: no cover - optional dependency
    requests = None  # type: ignore


LOGGER = logging.getLogger(__name__)

class SpeechEngineUnavailable(RuntimeError):
    """Raised when the required speech library is not installed."""


@dataclass
class SpeechSynthesizer:
    voice: Optional[str] = None
    rate: Optional[int] = None
    elevenlabs_api_key: Optional[str] = None
    elevenlabs_voice: Optional[str] = None
    elevenlabs_language: str = "tr"
    elevenlabs_model: str = "eleven_multilingual_v2"
    _elevenlabs_ready: bool = field(default=False, init=False, repr=False)
    _elevenlabs_voice_id: Optional[str] = field(default=None, init=False, repr=False)
    _default_turkish_voices: tuple[str, ...] = field(
        default=(
            "eleven_turkish_female",
            "eleven_turkish_male",
            "melike",
            "omer",
        ),
        init=False,
        repr=False,
    )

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
        if requests is None:
            LOGGER.debug("requests kütüphanesi bulunamadı, ElevenLabs devre dışı bırakıldı.")
            return False
        self._discover_elevenlabs_voice()
        if not self._elevenlabs_voice_id and self.elevenlabs_voice:
            candidate = self.elevenlabs_voice.strip()
            if any(ch.isdigit() for ch in candidate) and len(candidate) >= 10:
                self._elevenlabs_voice_id = candidate
            else:
                LOGGER.warning("ElevenLabs sesi doğrulanamadı: %s", self.elevenlabs_voice)
                return False
        if not self._elevenlabs_voice_id and not self.elevenlabs_voice:
            # ElevenLabs Türkçe sesleri için bilinen kimliklerden birini deneyin.
            for candidate in self._default_turkish_voices:
                if candidate:
                    self._elevenlabs_voice_id = candidate
                    break
        if not self._elevenlabs_voice_id and not self.elevenlabs_voice:
            LOGGER.warning("ElevenLabs için uygun bir ses bulunamadı.")
            return False
        self._elevenlabs_ready = True
        return True

    def _speak_with_elevenlabs(self, text: str) -> bool:
        if not self._elevenlabs_ready or requests is None:
            return False
        voice_id = self._elevenlabs_voice_id or self.elevenlabs_voice
        if not voice_id:
            return False
        headers = {
            "xi-api-key": self.elevenlabs_api_key or "",
            "Accept": "application/octet-stream",
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "model_id": self.elevenlabs_model,
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.5},
            "output_format": "pcm_44100",
        }
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
        try:
            with requests.post(url, headers=headers, json=payload, timeout=60, stream=True) as response:
                response.raise_for_status()
                return self._play_pcm_stream(response.iter_content(chunk_size=4096))
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("ElevenLabs isteği başarısız oldu: %s", exc)
            return False

    def _discover_elevenlabs_voice(self) -> None:
        if requests is None:
            return
        try:
            response = requests.get(
                "https://api.elevenlabs.io/v1/voices",
                headers={"xi-api-key": self.elevenlabs_api_key or ""},
                timeout=10,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("ElevenLabs sesleri alınamadı: %s", exc)
            return

        desired = self.elevenlabs_language.lower()
        preferred = (self.elevenlabs_voice or "").strip().lower()
        voices = payload.get("voices", []) if isinstance(payload, dict) else []
        for voice in voices:
            languages = voice.get("languages") or voice.get("language") or []
            if isinstance(languages, dict):
                languages = [languages]
            match_found = False
            for language in languages:
                code = ""
                if isinstance(language, str):
                    code = language.lower()
                elif isinstance(language, dict):
                    code = str(
                        language.get("language")
                        or language.get("language_id")
                        or language.get("name")
                        or ""
                    ).lower()
                if desired in code:
                    match_found = True
                    break
            name = str(voice.get("name") or "")
            voice_id = str(voice.get("voice_id") or "")
            if preferred and preferred not in {name.lower(), voice_id.lower()}:
                continue
            if not match_found and not preferred:
                continue
            if voice_id:
                self._elevenlabs_voice_id = voice_id
                self.elevenlabs_voice = name or voice_id
                LOGGER.info("ElevenLabs Türkçe ses seçildi: %s", self.elevenlabs_voice)
                return

        if preferred:
            LOGGER.warning("Belirtilen ElevenLabs sesi bulunamadı: %s", self.elevenlabs_voice)
        else:
            LOGGER.info("Türkçe ses bulunamadı, ElevenLabs varsayılan sesi kullanılacak.")

    def _play_pcm_stream(self, stream: Iterable[bytes]) -> bool:
        if pyaudio is None:
            LOGGER.warning("PyAudio bulunamadı, ElevenLabs sesi çalınamadı.")
            return False
        pa = pyaudio.PyAudio()
        try:
            player = pa.open(format=pyaudio.paInt16, channels=1, rate=44100, output=True)
            try:
                for chunk in stream:
                    if chunk:
                        player.write(chunk)
            finally:
                player.stop_stream()
                player.close()
        finally:
            pa.terminate()
        return True


@dataclass
class SpeechRecognizer:
    energy_threshold: int = 300
    pause_threshold: float = 1.4
    phrase_time_limit: Optional[int] = 15

    def listen(self, timeout: Optional[int] = None) -> str:
        if sr is None:
            raise SpeechEngineUnavailable(
                "speech_recognition kütüphanesi eksik. `pip install SpeechRecognition` komutunu çalıştırın."
            )
        recognizer = sr.Recognizer()
        recognizer.energy_threshold = self.energy_threshold
        recognizer.pause_threshold = self.pause_threshold
        recognizer.dynamic_energy_threshold = True
        with sr.Microphone() as source:
            audio = recognizer.listen(
                source,
                timeout=timeout,
                phrase_time_limit=self.phrase_time_limit,
            )
        try:
            return recognizer.recognize_google(audio, language="tr-TR")
        except sr.UnknownValueError:
            return ""


__all__ = ["SpeechSynthesizer", "SpeechRecognizer", "SpeechEngineUnavailable"]

