"""Speech to text and text to speech wrappers."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import tempfile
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

try:  # pragma: no cover - optional dependency
    import numpy as np
except ImportError:  # pragma: no cover - optional dependency
    np = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import sounddevice as sd
except ImportError:  # pragma: no cover - optional dependency
    sd = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import torch
except ImportError:  # pragma: no cover - optional dependency
    torch = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import transformers
except ImportError:  # pragma: no cover - optional dependency
    transformers = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from TTS.api import TTS as CoquiTTS
except ImportError:  # pragma: no cover - optional dependency
    CoquiTTS = None  # type: ignore

import requests

from assistant.speech.voices import XTTS_SPEAKERS


LOGGER = logging.getLogger(__name__)

_VOICE_MODE_EVENT = threading.Event()
_ELEVENLABS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
_ELEVENLABS_DEFAULT_VOICE = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")

DEFAULT_VOICE_TONE = "Tanja Adelina"

_XTTS_LOCK = threading.Lock()
_XTTS_MODEL: Optional[object] = None
_SPEAKER_LOOKUP = {voice.lower(): voice for voice in XTTS_SPEAKERS}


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


def _resolve_speaker_name(name: Optional[str]) -> str:
    if not name:
        return DEFAULT_VOICE_TONE
    token = " ".join(name.strip().lower().split())
    if not token:
        return DEFAULT_VOICE_TONE
    if token in _SPEAKER_LOOKUP:
        return _SPEAKER_LOOKUP[token]
    for speaker_key, speaker_name in _SPEAKER_LOOKUP.items():
        if token in speaker_key:
            return speaker_name
    return DEFAULT_VOICE_TONE


def _patch_transformers_beam_search() -> None:
    """Patch Transformers so Coqui XTTS can import BeamSearchScorer reliably."""

    if transformers is None:  # pragma: no cover - optional dependency
        raise SpeechEngineUnavailable(
            "transformers kütüphanesi eksik. `pip install transformers` komutunu çalıştırın."
        )

    if hasattr(transformers, "BeamSearchScorer"):
        return

    candidates = (
        "transformers.generation.beam_search",
        "transformers.generation",
    )

    last_error: Optional[Exception] = None
    for dotted in candidates:
        try:
            module = __import__(dotted, fromlist=["BeamSearchScorer"])
            scorer = getattr(module, "BeamSearchScorer")
        except Exception as exc:  # pragma: no cover - import guard
            last_error = exc
            continue
        else:
            setattr(transformers, "BeamSearchScorer", scorer)
            return

    raise SpeechEngineUnavailable(
        "transformers BeamSearchScorer bulunamadı. `pip install \"transformers<4.49\"` komutunu "
        "çalıştırabilir veya mevcut sürümü güncelleyebilirsiniz."
    ) from last_error


def _ensure_xtts_model() -> object:
    if CoquiTTS is None:
        raise SpeechEngineUnavailable(
            "Coqui TTS kütüphanesi eksik. `pip install TTS` komutunu çalıştırın."
        )
    if np is None:
        raise SpeechEngineUnavailable("numpy kütüphanesi eksik. `pip install numpy` komutunu çalıştırın.")
    if sd is None:
        raise SpeechEngineUnavailable(
            "sounddevice kütüphanesi eksik. `pip install sounddevice` komutunu çalıştırın."
        )

    global _XTTS_MODEL
    with _XTTS_LOCK:
        if _XTTS_MODEL is None:
            _patch_transformers_beam_search()
            model = CoquiTTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2")
            device = "cpu"
            if torch is not None and torch.cuda.is_available():  # pragma: no cover - hardware dependent
                device = "cuda"
            try:
                model.to(device)
            except Exception:  # pragma: no cover - runtime guard
                pass
            _XTTS_MODEL = model
        return _XTTS_MODEL


def speak_xtts(text: str, speaker: str = DEFAULT_VOICE_TONE, lang: str = "tr") -> None:
    """Generate speech with XTTS and play it back immediately."""

    cleaned = re.sub(r"[\.,!?;:]", "", text or "")
    if not cleaned:
        return
    model = _ensure_xtts_model()
    resolved_speaker = _resolve_speaker_name(speaker)
    waveform = model.tts(
        text=cleaned,
        speaker=resolved_speaker,
        language=lang,
        split_sentences=False,
    )
    array = np.array(waveform, dtype=np.float32)
    if array.size == 0:
        raise SpeechEngineUnavailable("XTTS boş ses verisi döndürdü.")
    peak = float(np.max(np.abs(array)))
    if peak > 0:
        array = array / peak
    sd.play(array.astype(np.float32), samplerate=24_000)
    sd.wait()


class SpeechEngineUnavailable(RuntimeError):
    """Raised when the required speech library is not installed."""


@dataclass
class SpeechSynthesizer:
    """Text-to-speech wrapper that prefers XTTS with ElevenLabs fallback."""

    tts_endpoint: str = field(default_factory=lambda: os.getenv("TTS_ENDPOINT_URL", "http://127.0.0.1:7860/"))
    tts_speed: float = 1.0
    tts_pitch: float = 1.0
    voice_tone: str = DEFAULT_VOICE_TONE
    voice_language: str = "tr"
    _stop_event: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    _engine_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _active_player: Optional[tuple[Optional[object], Optional[object]]] = field(default=None, init=False, repr=False)
    _client: Optional[Client] = field(default=None, init=False, repr=False)
    _client_endpoint: Optional[str] = field(default=None, init=False, repr=False)
    _xtts_disabled: bool = field(default=False, init=False, repr=False)
    _elevenlabs_disabled: bool = field(default=False, init=False, repr=False)
    _pending_cleanup: list[Path] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        self.tts_endpoint = (self.tts_endpoint or "http://127.0.0.1:7860/").strip() or "http://127.0.0.1:7860/"
        self.tts_speed = self._coerce_float(self.tts_speed, 1.0)
        self.tts_pitch = self._coerce_float(self.tts_pitch, 1.0)
        self.voice_tone = _resolve_speaker_name(self.voice_tone)
        self.voice_language = (self.voice_language or "tr").strip() or "tr"

    def speak(self, text: str, stop_signal: Optional[threading.Event] = None) -> None:
        if not text:
            return
        clean_text = clean_text_for_tts(text)
        if not clean_text:
            clean_text = "Bir bağlantı paylaşıldı."
        signal = stop_signal or self._stop_event
        signal.clear()

        if not self._xtts_disabled:
            try:
                if self._speak_xtts(clean_text, signal):
                    self._cleanup_temp_files()
                    return
            except SpeechEngineUnavailable as exc:
                LOGGER.info("XTTS devre dışı bırakıldı: %s", exc)
                self._xtts_disabled = True
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.warning("XTTS sentezi başarısız oldu: %s", exc)
                self._xtts_disabled = True

        audio_path: Optional[Path] = None
        if not self._elevenlabs_disabled:
            try:
                audio_path = self._synthesize_elevenlabs(clean_text)
            except SpeechEngineUnavailable as exc:
                LOGGER.info("ElevenLabs yedeği devre dışı: %s", exc)
                self._elevenlabs_disabled = True
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.warning("ElevenLabs isteği başarısız oldu: %s", exc)
                if "voice_not_found" in str(exc).lower():
                    self._elevenlabs_disabled = True

        if audio_path is None and not self._elevenlabs_disabled:
            self._elevenlabs_disabled = True
        if audio_path is None:
            try:
                audio_path = self._synthesize(clean_text)
            except SpeechEngineUnavailable as exc:
                LOGGER.error("TTS istemcisi kullanılamıyor: %s", exc)
                LOGGER.debug("Seslendirilmek istenen metin: %s", clean_text)
                return
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.warning("TTS çıktısı alınamadı: %s", exc)
                audio_path = None

        if audio_path is None:
            LOGGER.warning("TTS çıktısı alınamadı, metin okunamadı: %s", clean_text)
            return

        played = False
        try:
            played = self._play_audio_file(audio_path, stop_signal=signal)
        finally:
            signal.clear()
            self._cleanup_temp_files()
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
                if hasattr(player, "stop_stream"):
                    player.stop_stream()
                elif hasattr(player, "stop"):
                    player.stop()
            with contextlib.suppress(Exception):
                if hasattr(player, "close"):
                    player.close()
        if _pa is not None:
            with contextlib.suppress(Exception):
                if hasattr(_pa, "terminate"):
                    _pa.terminate()
        with self._engine_lock:
            self._active_player = None

    def set_voice_tone(self, tone: str) -> None:
        self.voice_tone = _resolve_speaker_name(tone)

    def available_voices(self) -> list[str]:
        return list(XTTS_SPEAKERS)

    def get_voice_tone(self) -> str:
        return self.voice_tone

    def _speak_xtts(self, text: str, stop_signal: Optional[threading.Event]) -> bool:
        if np is None:
            raise SpeechEngineUnavailable("numpy kütüphanesi eksik. `pip install numpy` komutunu çalıştırın.")
        model = _ensure_xtts_model()
        waveform = model.tts(
            text=text,
            speaker=_resolve_speaker_name(self.voice_tone),
            language=self.voice_language,
            split_sentences=False,
        )
        array = np.array(waveform, dtype=np.float32)
        if array.size == 0:
            return False
        peak = float(np.max(np.abs(array)))
        if peak > 0:
            array = array / peak
        return self._play_xtts_array(array, stop_signal)

    def _play_xtts_array(self, array: "np.ndarray", stop_signal: Optional[threading.Event]) -> bool:
        if np is None:
            raise SpeechEngineUnavailable("numpy kütüphanesi eksik. `pip install numpy` komutunu çalıştırın.")
        frames = array.astype(np.float32)
        if frames.size == 0:
            return False

        if sd is not None:
            try:
                stream = sd.OutputStream(samplerate=24_000, channels=1, dtype="float32", blocksize=1024)
            except Exception as exc:  # pragma: no cover - runtime guard
                LOGGER.debug("sounddevice akışı açılamadı: %s", exc)
            else:
                try:
                    stream.start()
                    with self._engine_lock:
                        self._active_player = (None, stream)
                    index = 0
                    total = frames.shape[0]
                    while index < total:
                        if stop_signal is not None and stop_signal.is_set():
                            break
                        end = min(index + 1024, total)
                        chunk = frames[index:end]
                        if chunk.size == 0:
                            break
                        stream.write(chunk.reshape(-1, 1))
                        index = end
                finally:
                    with contextlib.suppress(Exception):
                        stream.stop()
                    with contextlib.suppress(Exception):
                        stream.close()
                    with self._engine_lock:
                        self._active_player = None
                return True

        pcm = (frames * 32767).astype(np.int16).tobytes()
        chunk_size = 4096
        chunks = (pcm[index : index + chunk_size] for index in range(0, len(pcm), chunk_size))
        return self._play_pcm_stream(chunks, stop_signal=stop_signal, sample_rate=24_000)

    def _synthesize_elevenlabs(self, text: str) -> Optional[Path]:
        api_key = os.getenv("ELEVENLABS_API_KEY")
        voice_id = _ELEVENLABS_DEFAULT_VOICE.strip() if _ELEVENLABS_DEFAULT_VOICE else ""
        if not api_key or not voice_id:
            raise SpeechEngineUnavailable("ElevenLabs API anahtarı veya ses kimliği tanımlı değil.")

        headers = {
            "xi-api-key": api_key,
            "Accept": "audio/mpeg",
        }
        payload = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.7},
        }
        response = requests.post(
            _ELEVENLABS_URL.format(voice_id=voice_id),
            headers=headers,
            json=payload,
            stream=True,
            timeout=60,
        )
        if response.status_code >= 400:
            detail = None
            with contextlib.suppress(Exception):
                detail = response.json()
            if detail is None:
                detail = response.text
            LOGGER.warning("ElevenLabs hatası: %s", detail)
            if isinstance(detail, dict):
                message = str(detail)
                if "voice_not_found" in message or "quota" in message:
                    raise SpeechEngineUnavailable("ElevenLabs isteği reddedildi.")
            return None

        with tempfile.NamedTemporaryFile("wb", delete=False, suffix=".mp3") as handle:
            for chunk in response.iter_content(chunk_size=4096):
                if chunk:
                    handle.write(chunk)
            temp_path = Path(handle.name)
        self._pending_cleanup.append(temp_path)
        return temp_path

    def _cleanup_temp_files(self) -> None:
        while self._pending_cleanup:
            path = self._pending_cleanup.pop()
            with contextlib.suppress(Exception):
                path.unlink()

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
    "speak_xtts",
    "DEFAULT_VOICE_TONE",
]

