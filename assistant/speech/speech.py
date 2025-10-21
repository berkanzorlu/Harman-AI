"""Speech to text and text to speech wrappers."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import threading
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

try:  # pragma: no cover - optional dependency
    import speech_recognition as sr
except ImportError:  # pragma: no cover - optional dependency
    sr = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from gradio_client import Client
except ImportError:  # pragma: no cover - optional dependency
    Client = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from pydub import AudioSegment
except ImportError:  # pragma: no cover - optional dependency
    AudioSegment = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import pyaudio
except ImportError:  # pragma: no cover - optional dependency
    pyaudio = None  # type: ignore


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

class SpeechEngineUnavailable(RuntimeError):
    """Raised when the required speech library is not installed."""


@dataclass
class SpeechSynthesizer:
    """Text-to-speech wrapper that streams audio from a Gradio endpoint."""

    tts_endpoint: str = field(default_factory=lambda: os.getenv("TTS_ENDPOINT_URL", "http://127.0.0.1:7860/"))
    tts_speed: float = 1.0
    tts_pitch: float = 1.0
    _stop_event: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    _engine_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _active_player: Optional[tuple[Optional[object], Optional[object]]] = field(default=None, init=False, repr=False)
    _client: Optional[Client] = field(default=None, init=False, repr=False)
    _client_endpoint: Optional[str] = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        self.tts_endpoint = (self.tts_endpoint or "http://127.0.0.1:7860/").strip() or "http://127.0.0.1:7860/"
        self.tts_speed = self._coerce_float(self.tts_speed, 1.0)
        self.tts_pitch = self._coerce_float(self.tts_pitch, 1.0)

    def speak(self, text: str, stop_signal: Optional[threading.Event] = None) -> None:
        if not text:
            return
        clean_text = clean_text_for_tts(text)
        if not clean_text:
            clean_text = "Bir bağlantı paylaşıldı."
        signal = stop_signal or self._stop_event
        signal.clear()
        try:
            audio_path = self._synthesize(clean_text)
        except SpeechEngineUnavailable as exc:
            LOGGER.error("TTS istemcisi kullanılamıyor: %s", exc)
            LOGGER.debug("Seslendirilmek istenen metin: %s", clean_text)
            return
        if audio_path is None:
            LOGGER.warning("TTS çıktısı alınamadı, metin okunamadı: %s", clean_text)
            return
        played = False
        try:
            played = self._play_audio_file(audio_path, stop_signal=signal)
        finally:
            signal.clear()
        if not played:
            LOGGER.warning("Ses dosyası oynatılamadı: %s", audio_path)

    def stop(self) -> None:
        """Request the currently playing speech to stop immediately."""

        self._stop_event.set()
        with self._engine_lock:
            active = self._active_player
        if active is None:
            return
        _pa, player = active
        if player is not None:
            with contextlib.suppress(Exception):
                player.stop_stream()
        with self._engine_lock:
            self._active_player = None

    def _coerce_float(self, value: object, default: float) -> float:
        try:
            return float(value)  # type: ignore[arg-type]
        except Exception:  # pragma: no cover - defensive
            return default

    def _ensure_client(self) -> Client:
        if Client is None:
            raise SpeechEngineUnavailable(
                "gradio_client kütüphanesi eksik. `pip install gradio_client` komutunu çalıştırın."
            )
        endpoint = self.tts_endpoint.rstrip("/") or "http://127.0.0.1:7860"
        if self._client is None or self._client_endpoint != endpoint:
            self._client = Client(endpoint)
            self._client_endpoint = endpoint
        return self._client

    def _synthesize(self, text: str) -> Optional[Path]:
        try:
            client = self._ensure_client()
        except SpeechEngineUnavailable:
            raise
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("TTS istemcisi oluşturulamadı: %s", exc)
            return None
        try:
            result = client.predict(
                text=text,
                speed=self.tts_speed,
                pitch=self.tts_pitch,
                api_name="/tts_generate",
            )
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("TTS isteği başarısız oldu: %s", exc)
            return None

        candidates = list(self._iter_result_paths(result))
        if not candidates:
            LOGGER.warning("TTS sunucusu geçerli bir ses dosyası döndürmedi: %r", result)
            return None

        def _pick(ext: str) -> Optional[Path]:
            for item in candidates:
                if item.suffix.lower() == ext and item.is_file():
                    return item
            return None

        # Gradio döndürdüğü değerlerde WAV ilk sırada gelebilir ancak MP3 genellikle
        # PCM uyumlu olup doğrudan çalınabilir. Önce MP3 dosyasını tercih ediyoruz.
        preferred = _pick(".mp3") or _pick(".wav")
        if preferred is not None:
            return preferred

        for candidate in candidates:
            if candidate.is_file():
                return candidate

        LOGGER.warning("TTS sunucusu okunabilir bir dosya döndürmedi: %r", result)
        return None

    def _iter_result_paths(self, result: object) -> Iterable[Path]:
        def _expand(value: object) -> Iterable[Path]:
            if value is None:
                return []
            if isinstance(value, (list, tuple, set)):
                paths: list[Path] = []
                for item in value:
                    paths.extend(_expand(item))
                return paths
            if isinstance(value, dict):
                paths: list[Path] = []
                for item in value.values():
                    paths.extend(_expand(item))
                return paths
            if isinstance(value, str):
                token = value.strip()
                if token.startswith("file="):
                    token = token[5:]
                return [Path(token)]
            return []

        for candidate in _expand(result):
            yield candidate

    def _play_audio_file(self, path: Path, stop_signal: Optional[threading.Event] = None) -> bool:
        suffix = path.suffix.lower()
        if suffix == ".mp3":
            if AudioSegment is None:
                LOGGER.warning("MP3 oynatmak için pydub gereklidir. `pip install pydub` komutunu çalıştırın.")
                return False
            try:
                segment = AudioSegment.from_file(path, format="mp3")
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.warning("MP3 dosyası okunamadı: %s", exc)
                return False
            pcm = segment.set_frame_rate(44100).set_channels(1).set_sample_width(2)
            raw = pcm.raw_data
            chunk_size = 4096
            chunks = (raw[index : index + chunk_size] for index in range(0, len(raw), chunk_size))
            return self._play_pcm_stream(chunks, stop_signal=stop_signal, sample_rate=pcm.frame_rate)

        return self._play_wav_file(path, stop_signal=stop_signal)

    def _play_wav_file(self, path: Path, stop_signal: Optional[threading.Event] = None) -> bool:
        if pyaudio is None:
            LOGGER.warning("PyAudio bulunamadı, WAV çıktısı çalınamadı. `pip install PyAudio` komutunu çalıştırın.")
            return False
        if not path.is_file():
            LOGGER.warning("WAV dosyası bulunamadı: %s", path)
            return False
        try:
            wf = wave.open(str(path), "rb")
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("WAV dosyası açılamadı: %s", exc)
            return False
        pa = pyaudio.PyAudio()
        try:
            stream = pa.open(
                format=pa.get_format_from_width(wf.getsampwidth()),
                channels=wf.getnchannels(),
                rate=wf.getframerate(),
                output=True,
                frames_per_buffer=2048,
            )
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("Ses çıkış cihazı açılamadı: %s", exc)
            with contextlib.suppress(Exception):
                wf.close()
            with contextlib.suppress(Exception):
                pa.terminate()
            return False

        with self._engine_lock:
            self._active_player = (pa, stream)

        try:
            data = wf.readframes(2048)
            while data:
                if stop_signal is not None and stop_signal.is_set():
                    break
                stream.write(data, exception_on_underflow=False)
                data = wf.readframes(2048)
        finally:
            with contextlib.suppress(Exception):
                wf.close()
            with contextlib.suppress(Exception):
                stream.stop_stream()
            with contextlib.suppress(Exception):
                stream.close()
            with contextlib.suppress(Exception):
                pa.terminate()
            with self._engine_lock:
                self._active_player = None
        return True

    def _play_pcm_stream(
        self,
        stream: Iterable[bytes],
        stop_signal: Optional[threading.Event] = None,
        sample_rate: int = 44100,
        channels: int = 1,
    ) -> bool:
        if pyaudio is None:
            LOGGER.warning("PyAudio bulunamadı, PCM akışı çalınamadı. `pip install PyAudio` komutunu çalıştırın.")
            return False
        pa = pyaudio.PyAudio()
        try:
            player = pa.open(
                format=pyaudio.paInt16,
                channels=channels,
                rate=sample_rate,
                output=True,
                frames_per_buffer=2048,
            )
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("Ses çıkış cihazı açılamadı: %s", exc)
            with contextlib.suppress(Exception):
                pa.terminate()
            return False

        with self._engine_lock:
            self._active_player = (pa, player)

        try:
            for chunk in stream:
                if stop_signal is not None and stop_signal.is_set():
                    break
                if not chunk:
                    continue
                player.write(bytes(chunk), exception_on_underflow=False)
        finally:
            with contextlib.suppress(Exception):
                player.stop_stream()
            with contextlib.suppress(Exception):
                player.close()
            with contextlib.suppress(Exception):
                pa.terminate()
            with self._engine_lock:
                self._active_player = None
        return True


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

