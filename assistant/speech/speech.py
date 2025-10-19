"""Speech to text and text to speech wrappers."""

from __future__ import annotations

import contextlib
import io
import logging
import re
import threading
from dataclasses import dataclass, field
from typing import Iterable, Iterator, Optional

try:  # pragma: no cover - optional dependency
    import pyttsx3
except ImportError:  # pragma: no cover - optional dependency
    pyttsx3 = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import speech_recognition as sr
except ImportError:  # pragma: no cover - optional dependency
    sr = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import requests
except ImportError:  # pragma: no cover - optional dependency
    requests = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from pydub import AudioSegment
except ImportError:  # pragma: no cover - optional dependency
    AudioSegment = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import pyaudio
except ImportError:  # pragma: no cover - optional dependency
    pyaudio = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from elevenlabs import ElevenLabs, VoiceSettings
except ImportError:  # pragma: no cover - optional dependency
    ElevenLabs = None  # type: ignore
    VoiceSettings = None  # type: ignore


LOGGER = logging.getLogger(__name__)

_VOICE_MODE_EVENT = threading.Event()


def set_voice_mode_active(active: bool) -> None:
    """Toggle the global voice-mode flag used by auxiliary services."""

    if active:
        _VOICE_MODE_EVENT.set()
    else:
        _VOICE_MODE_EVENT.clear()


def is_voice_mode_active() -> bool:
    """Return ``True`` when the voice interaction loop is running."""

    return _VOICE_MODE_EVENT.is_set()

_URL_PATTERN = re.compile(
    r"(https?://\S+|www\.\S+|\b[\w-]+\.(?:com|net|org)\S*|youtu\.be/\S+)",
    re.IGNORECASE,
)


def clean_text_for_tts(text: str) -> str:
    """Remove noisy URL fragments before the text reaches the TTS engine."""

    if not text:
        return ""

    def _replace(match: re.Match[str]) -> str:
        token = match.group(0).lower()
        if "youtube" in token:
            return " bir YouTube bağlantısı "
        return " bir bağlantı "

    cleaned = _URL_PATTERN.sub(_replace, text)
    cleaned = re.sub(r"\b(?:https?|www|youtu\.be)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\.(?:com|net|org)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _prepend_chunk(first: bytes, iterator: Iterator[bytes]) -> Iterator[bytes]:
    yield first
    yield from iterator

class SpeechEngineUnavailable(RuntimeError):
    """Raised when the required speech library is not installed."""


@dataclass
class SpeechSynthesizer:
    voice: Optional[str] = None
    rate: Optional[int] = None
    elevenlabs_api_key: Optional[str] = None
    elevenlabs_voice: Optional[str] = None
    elevenlabs_voice_id: Optional[str] = None
    elevenlabs_language: str = "tr"
    elevenlabs_model: str = "eleven_multilingual_v2"
    _elevenlabs_ready: bool = field(default=False, init=False, repr=False)
    _elevenlabs_voice_id: Optional[str] = field(default=None, init=False, repr=False)
    fallback_elevenlabs_voice_id: Optional[str] = field(
        default="21m00Tcm4TlvDq8ikWAM",
        init=False,
        repr=False,
    )
    _default_turkish_voice_aliases: tuple[str, ...] = field(
        default=(
            "belgin",
            "buse",
            "melike",
            "omer",
            "turkish",
        ),
        init=False,
        repr=False,
    )
    _elevenlabs_catalog: list[dict] | None = field(default=None, init=False, repr=False)
    _failed_voice_ids: set[str] = field(default_factory=set, init=False, repr=False)
    _prefer_mp3: bool = field(default=True, init=False, repr=False)
    _elevenlabs_disabled_reason: Optional[str] = field(
        default=None, init=False, repr=False
    )
    _elevenlabs_disabled_logged: bool = field(default=False, init=False, repr=False)
    _stop_event: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    _engine_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _active_engine: Optional[object] = field(default=None, init=False, repr=False)

    def speak(self, text: str, stop_signal: Optional[threading.Event] = None) -> None:
        if not text:
            return
        clean_text = clean_text_for_tts(text)
        if not clean_text:
            clean_text = "Bir bağlantı paylaşıldı."
        signal = stop_signal or self._stop_event
        signal.clear()
        try:
            if self._ensure_elevenlabs():
                if self._speak_with_elevenlabs(clean_text, stop_signal=signal):
                    return
            if pyttsx3 is None:
                raise SpeechEngineUnavailable(
                    "pyttsx3 kütüphanesi eksik. `pip install pyttsx3` komutunu çalıştırın."
                )
            engine = pyttsx3.init()
            with self._engine_lock:
                self._active_engine = engine
            if self.voice is not None:
                engine.setProperty("voice", self.voice)
            if self.rate is not None:
                engine.setProperty("rate", self.rate)
            engine.say(clean_text)
            try:
                engine.runAndWait()
            finally:
                with self._engine_lock:
                    self._active_engine = None
        finally:
            signal.clear()

    def stop(self) -> None:
        """Request the currently playing speech to stop immediately."""

        self._stop_event.set()
        with self._engine_lock:
            engine = self._active_engine
        if engine is not None:
            with contextlib.suppress(Exception):
                engine.stop()

    def _ensure_elevenlabs(self) -> bool:
        if self._elevenlabs_ready:
            return True
        if self._elevenlabs_disabled_reason:
            if not self._elevenlabs_disabled_logged:
                LOGGER.info(
                    "ElevenLabs devre dışı bırakıldı: %s",
                    self._elevenlabs_disabled_reason,
                )
                self._elevenlabs_disabled_logged = True
            return False
        if not self.elevenlabs_api_key:
            return False
        if requests is None:
            LOGGER.debug("requests kütüphanesi bulunamadı, ElevenLabs devre dışı bırakıldı.")
            return False
        voices = self._fetch_elevenlabs_voices()
        manual_candidates = [self.elevenlabs_voice_id]
        if self.elevenlabs_voice:
            manual_candidates.append(self.elevenlabs_voice)
        for candidate in manual_candidates:
            normalized = (candidate or "").strip()
            if not normalized:
                continue
            if self._assign_voice(normalized, voices):
                break
            LOGGER.warning("Belirtilen ElevenLabs sesi bulunamadı: %s", normalized)
        if not self._elevenlabs_voice_id:
            for alias in self._default_turkish_voice_aliases:
                if self._assign_voice(alias, voices):
                    break
        if not self._elevenlabs_voice_id:
            self._assign_voice_by_language(voices)
        if not self._elevenlabs_voice_id and self.fallback_elevenlabs_voice_id:
            if self._assign_voice(self.fallback_elevenlabs_voice_id, voices):
                if not self.elevenlabs_voice:
                    self.elevenlabs_voice = "Varsayılan ElevenLabs"
                LOGGER.info(
                    "ElevenLabs yedek ses ID'si kullanılacak: %s",
                    self.fallback_elevenlabs_voice_id,
                )
            else:
                # Son çare olarak doğrulama yapamıyor olsak da fallback ID'yi doğrudan kullan.
                self._elevenlabs_voice_id = self.fallback_elevenlabs_voice_id
                if not self.elevenlabs_voice:
                    self.elevenlabs_voice = "Varsayılan ElevenLabs"
                LOGGER.info(
                    "ElevenLabs için doğrudan yedek ses ID'si kullanılacak: %s",
                    self.fallback_elevenlabs_voice_id,
                )
        if not self._elevenlabs_voice_id:
            LOGGER.warning("ElevenLabs için uygun bir ses bulunamadı.")
            return False
        self._elevenlabs_ready = True
        self._elevenlabs_disabled_reason = None
        self._elevenlabs_disabled_logged = False
        return True

    def _speak_with_elevenlabs(
        self, text: str, stop_signal: Optional[threading.Event] = None
    ) -> bool:
        if not self._elevenlabs_ready or requests is None:
            return False
        voice_id = self._elevenlabs_voice_id
        if not voice_id:
            return False
        use_mp3 = self._prefer_mp3 and AudioSegment is not None
        headers = {
            "xi-api-key": self.elevenlabs_api_key or "",
            "Accept": "audio/mpeg" if use_mp3 else "application/octet-stream",
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "model_id": self.elevenlabs_model,
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.5},
            "output_format": "mp3_44100_128" if use_mp3 else "pcm_44100_16bit",
        }
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
        try:
            with requests.post(url, headers=headers, json=payload, timeout=60, stream=True) as response:
                if response.status_code == 404:
                    self._failed_voice_ids.add(str(voice_id).lower())
                    LOGGER.warning("ElevenLabs sesi bulunamadı (404): %s", voice_id)
                    self._elevenlabs_ready = False
                    if self._ensure_elevenlabs() and (self._elevenlabs_voice_id or "").lower() != str(voice_id).lower():
                        return self._speak_with_elevenlabs(text)
                    return False
                content_type = (response.headers.get("Content-Type") or "").lower()
                if "json" in content_type or "text" in content_type:
                    try:
                        detail = response.json()
                    except ValueError:
                        detail = response.text
                    handled = self._handle_elevenlabs_text_response(detail)
                    if not handled:
                        LOGGER.warning(
                            "ElevenLabs ses isteği ses yerine metin döndürdü: %s", detail
                        )
                    return False
                response.raise_for_status()
                iterator = response.iter_content(chunk_size=4096)
                first_chunk: Optional[bytes] = None
                for chunk in iterator:
                    if not chunk:
                        continue
                    first_chunk = chunk
                    break
                if first_chunk is None:
                    LOGGER.warning("ElevenLabs akışında veri bulunamadı.")
                    return False
                if self._looks_like_text(first_chunk):
                    remainder = first_chunk + b"".join(iterator)
                    try:
                        detail = remainder.decode("utf-8", errors="ignore")
                    except Exception:  # pragma: no cover - defensive
                        detail = str(remainder[:200])
                    LOGGER.warning("ElevenLabs akışı ses yerine metin döndürdü: %s", detail)
                    return False
                if use_mp3:
                    data = first_chunk + b"".join(iterator)
                    played = self._play_mp3_stream(data, stop_signal=stop_signal)
                    if played:
                        return True
                    if self._prefer_mp3:
                        self._prefer_mp3 = False
                        LOGGER.info(
                            "ElevenLabs MP3 oynatma başarısız oldu, PCM formatına geri dönülüyor."
                        )
                    return self._speak_with_elevenlabs(text)
                return self._play_pcm_stream(
                    _prepend_chunk(first_chunk, iterator), stop_signal=stop_signal
                )
        except Exception as exc:  # pragma: no cover - runtime guard
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status == 404:
                self._failed_voice_ids.add(str(voice_id).lower())
                LOGGER.warning("ElevenLabs sesi bulunamadı: %s", voice_id)
                self._elevenlabs_ready = False
            message = str(exc)
            if self._disable_on_quota_error(message):
                LOGGER.warning(
                    "ElevenLabs isteği başarısız oldu (quota): %s", message
                )
            else:
                LOGGER.warning("ElevenLabs isteği başarısız oldu: %s", message)
            return False

    def _looks_like_text(self, chunk: bytes) -> bool:
        if not chunk:
            return False
        sample = chunk[:128]
        text_chars = sum(32 <= byte <= 126 or byte in (9, 10, 13) for byte in sample)
        ratio = text_chars / max(1, len(sample))
        return ratio > 0.85

    def _fetch_elevenlabs_voices(self) -> list[dict]:
        if self._elevenlabs_catalog is not None:
            return self._elevenlabs_catalog
        self._elevenlabs_catalog = []
        if requests is None:
            return self._elevenlabs_catalog
        try:
            response = requests.get(
                "https://api.elevenlabs.io/v1/voices",
                headers={"xi-api-key": self.elevenlabs_api_key or ""},
                timeout=10,
            )
            response.raise_for_status()
            payload = response.json()
            voices = payload.get("voices", []) if isinstance(payload, dict) else []
            if isinstance(voices, list):
                self._elevenlabs_catalog = [voice for voice in voices if isinstance(voice, dict)]
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("ElevenLabs sesleri alınamadı: %s", exc)
        return self._elevenlabs_catalog

    _voice_id_pattern = re.compile(r"^[0-9A-Za-z]{20,}$")

    def _assign_voice(self, alias: str, voices: list[dict]) -> bool:
        candidate = alias.strip()
        if not candidate:
            return False
        normalized = candidate.lower()
        if normalized in self._failed_voice_ids:
            return False
        for voice in voices:
            name = str(voice.get("name") or "").strip()
            voice_id = str(voice.get("voice_id") or "").strip()
            display = str((voice.get("labels") or {}).get("display_name") or "").strip()
            comparisons = {name.lower(), voice_id.lower(), display.lower()}
            if normalized in comparisons or (normalized and normalized in name.lower()):
                chosen_id = voice_id or candidate
                if chosen_id:
                    if self._verify_voice_id(chosen_id):
                        self._elevenlabs_voice_id = chosen_id
                        self.elevenlabs_voice = name or candidate
                        LOGGER.info("ElevenLabs ses seçildi: %s (%s)", self.elevenlabs_voice, chosen_id)
                        return True
        if self._voice_id_pattern.match(candidate) and self._verify_voice_id(candidate):
            self._elevenlabs_voice_id = candidate
            LOGGER.info("ElevenLabs özel ses ID'si kullanılacak: %s", candidate)
            return True
        return False

    def _handle_elevenlabs_text_response(self, detail: object) -> bool:
        """Inspect JSON/text responses for quota and disable ElevenLabs when needed."""
        if isinstance(detail, dict):
            payload = detail.get("detail") if isinstance(detail.get("detail"), dict) else detail
            if isinstance(payload, dict):
                status = str(payload.get("status") or payload.get("code") or "").lower()
                message = str(payload.get("message") or payload.get("detail") or "")
                if self._disable_on_quota_error(f"{status} {message}"):
                    LOGGER.warning(
                        "ElevenLabs kotası aşıldı: %s", message or status or "bilinmiyor"
                    )
                    return True
        elif isinstance(detail, str):
            if self._disable_on_quota_error(detail):
                LOGGER.warning("ElevenLabs kotası aşıldı: %s", detail)
                return True
        return False

    def _disable_on_quota_error(self, message: str) -> bool:
        normalized = (message or "").lower()
        if not normalized:
            return False
        indicators = ("quota", "insufficient_credits", "credit", "limit")
        if any(token in normalized for token in indicators):
            self._disable_elevenlabs(
                "kota aşıldı veya bakiye yetersiz" if normalized else normalized
            )
            return True
        return False

    def _disable_elevenlabs(self, reason: str) -> None:
        self._elevenlabs_ready = False
        self._elevenlabs_voice_id = None
        self._elevenlabs_disabled_reason = reason
        self._elevenlabs_disabled_logged = False

    def _verify_voice_id(self, voice_id: str) -> bool:
        candidate = voice_id.strip()
        if not candidate or requests is None or not self.elevenlabs_api_key:
            return bool(candidate)
        key = candidate.lower()
        if key in self._failed_voice_ids:
            return False
        try:
            response = requests.get(
                f"https://api.elevenlabs.io/v1/voices/{candidate}",
                headers={"xi-api-key": self.elevenlabs_api_key},
                timeout=8,
            )
            if response.status_code == 404:
                self._failed_voice_ids.add(key)
                LOGGER.warning("ElevenLabs ses ID'si bulunamadı: %s", candidate)
                return False
            response.raise_for_status()
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.debug("ElevenLabs ses doğrulaması tamamlanamadı: %s", exc)
            return True
        return True

    def _assign_voice_by_language(self, voices: list[dict]) -> None:
        if not voices:
            return
        desired = self.elevenlabs_language.lower().strip()
        tokens = {desired}
        if desired.startswith("tr"):
            tokens.update({"turkish", "turk"})
        tokens = {token for token in tokens if token}
        for voice in voices:
            if not isinstance(voice, dict):
                continue
            search_space = []
            languages = voice.get("languages") or voice.get("language") or []
            if isinstance(languages, dict):
                languages = [languages]
            if isinstance(languages, list):
                for language in languages:
                    if isinstance(language, str):
                        search_space.append(language)
                    elif isinstance(language, dict):
                        search_space.extend(
                            str(language.get(key) or "")
                            for key in ("language", "language_id", "name")
                        )
            labels = voice.get("labels") or {}
            if isinstance(labels, dict):
                search_space.extend(str(value) for value in labels.values())
            for key in ("name", "description"):
                value = voice.get(key)
                if isinstance(value, str):
                    search_space.append(value)
            combined = " ".join(search_space).lower()
            if any(token and token in combined for token in tokens):
                voice_id = str(voice.get("voice_id") or "").strip()
                if voice_id:
                    name = str(voice.get("name") or voice_id)
                    if self._verify_voice_id(voice_id):
                        self._elevenlabs_voice_id = voice_id
                        self.elevenlabs_voice = name
                        LOGGER.info("ElevenLabs dil eşleşmesiyle ses seçildi: %s (%s)", name, voice_id)
                        return

    def _play_pcm_stream(
        self,
        stream: Iterable[bytes],
        stop_signal: Optional[threading.Event] = None,
        sample_rate: int = 44100,
        channels: int = 1,
    ) -> bool:
        if pyaudio is None:
            LOGGER.warning("PyAudio bulunamadı, ElevenLabs sesi çalınamadı.")
            return False
        pa = pyaudio.PyAudio()
        buffer = bytearray()
        try:
            player = pa.open(
                format=pyaudio.paInt16,
                channels=channels,
                rate=sample_rate,
                output=True,
                frames_per_buffer=2048,
            )
            try:
                for chunk in stream:
                    if stop_signal is not None and stop_signal.is_set():
                        break
                    if not chunk:
                        continue
                    buffer.extend(chunk)
                    usable = len(buffer) - (len(buffer) % 2)
                    if usable:
                        data = bytes(buffer[:usable])
                        player.write(data, exception_on_underflow=False)
                        del buffer[:usable]
                if buffer and (stop_signal is None or not stop_signal.is_set()):
                    if len(buffer) % 2:
                        buffer.append(0)
                    player.write(bytes(buffer), exception_on_underflow=False)
            finally:
                with contextlib.suppress(Exception):
                    player.stop_stream()
                with contextlib.suppress(Exception):
                    player.close()
        finally:
            with contextlib.suppress(Exception):
                pa.terminate()
        return True

    def _play_mp3_stream(
        self, data: bytes, stop_signal: Optional[threading.Event] = None
    ) -> bool:
        if not data:
            LOGGER.warning("ElevenLabs MP3 verisi boş döndü.")
            return False
        if AudioSegment is None:
            LOGGER.warning(
                "pydub bulunamadı, ElevenLabs MP3 çıktısı çalınamadı. pyttsx3'e geri dönülüyor."
            )
            return False
        try:
            segment = AudioSegment.from_file(io.BytesIO(data), format="mp3")
        except FileNotFoundError as exc:  # pragma: no cover - runtime guard
            LOGGER.warning(
                "pydub MP3 oynatımı için gerekli ffmpeg/ffprobe bulunamadı: %s", exc
            )
            self._prefer_mp3 = False
            return False
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("ElevenLabs MP3 verisi çözümlenemedi: %s", exc)
            return False
        pcm = segment.set_frame_rate(44100).set_channels(1).set_sample_width(2)
        raw = pcm.raw_data
        if not raw:
            LOGGER.warning("ElevenLabs MP3 akışı boş görünüyor.")
            return False
        chunk_size = 4096
        chunks = (raw[index : index + chunk_size] for index in range(0, len(raw), chunk_size))
        return self._play_pcm_stream(chunks, stop_signal=stop_signal, sample_rate=pcm.frame_rate)


@dataclass
class SpeechRecognizer:
    energy_threshold: int = 250
    pause_threshold: float = 2.2
    phrase_time_limit: Optional[int] = 25
    non_speaking_duration: float = 0.8

    def listen(self, timeout: Optional[int] = None) -> str:
        if sr is None:
            raise SpeechEngineUnavailable(
                "speech_recognition kütüphanesi eksik. `pip install SpeechRecognition` komutunu çalıştırın."
            )
        recognizer = sr.Recognizer()
        recognizer.energy_threshold = self.energy_threshold
        recognizer.pause_threshold = self.pause_threshold
        recognizer.non_speaking_duration = self.non_speaking_duration
        recognizer.dynamic_energy_threshold = True
        with sr.Microphone() as source:
            try:
                recognizer.adjust_for_ambient_noise(source, duration=0.6)
            except Exception:  # pragma: no cover - environment dependent
                pass
            audio = recognizer.listen(
                source,
                timeout=timeout,
                phrase_time_limit=self.phrase_time_limit,
            )
        try:
            return recognizer.recognize_google(audio, language="tr-TR")
        except sr.UnknownValueError:
            try:
                result = recognizer.recognize_google(audio, language="tr-TR", show_all=True)
            except sr.UnknownValueError:
                return ""
            if isinstance(result, dict):
                alternatives = result.get("alternative")
                if isinstance(alternatives, list):
                    for option in alternatives:
                        if isinstance(option, dict):
                            transcript = option.get("transcript")
                            if transcript:
                                return str(transcript)
            return ""


__all__ = [
    "SpeechSynthesizer",
    "SpeechRecognizer",
    "SpeechEngineUnavailable",
    "clean_text_for_tts",
    "set_voice_mode_active",
    "is_voice_mode_active",
]

