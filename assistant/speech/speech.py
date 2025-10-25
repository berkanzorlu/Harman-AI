"""Speech to text and text to speech wrappers."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import threading
import warnings
from dataclasses import dataclass, field
from typing import Iterable, Optional

# Gelecekteki uyarıları bastır (örnek: pytree uyarısı)
warnings.filterwarnings("ignore", category=FutureWarning)

try:  # optional dependencies
    import pyaudio
except ImportError:
    pyaudio = None  # type: ignore

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore

try:
    import sounddevice as sd
except ImportError:
    sd = None  # type: ignore

try:
    import torch
    from TTS.tts.models.xtts import XttsAudioConfig, XttsArgs
    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.config.shared_configs import BaseDatasetConfig

    # XTTS modelinin tüm güvenli sınıflarını whitelist'e ekle
    if hasattr(torch, "serialization") and hasattr(torch.serialization, "add_safe_globals"):
        torch.serialization.add_safe_globals([
            XttsAudioConfig,
            XttsArgs,
            XttsConfig,
            BaseDatasetConfig,
        ])
    else:  # pragma: no cover - depends on runtime torch version
        warnings.warn(
            "torch.serialization.add_safe_globals bulunamadı; XTTS modeli güvenli yükleme listesi atlandı.",
            RuntimeWarning,
        )

except ImportError:
    torch = None  # type: ignore

try:
    import transformers
except ImportError:
    transformers = None  # type: ignore

try:
    from TTS.api import TTS as CoquiTTS
except ImportError:
    CoquiTTS = None  # type: ignore

try:
    from modules.speech_to_text import (
        DEFAULT_SILENCE_DURATION as STT_DEFAULT_SILENCE_DURATION,
        DEFAULT_SILENCE_THRESHOLD as STT_DEFAULT_SILENCE_THRESHOLD,
        SAMPLERATE as STT_DEFAULT_SAMPLERATE,
        SpeechToTextError,
        transcribe_audio,
    )
except Exception:
    STT_DEFAULT_SILENCE_DURATION = 1.5
    STT_DEFAULT_SILENCE_THRESHOLD = 0.01
    STT_DEFAULT_SAMPLERATE = 16_000

    class _FallbackSpeechError(RuntimeError):
        pass

    SpeechToTextError = _FallbackSpeechError  # type: ignore
    transcribe_audio = None  # type: ignore

from assistant.speech.voices import XTTS_SPEAKERS

LOGGER = logging.getLogger(__name__)

_VOICE_MODE_EVENT = threading.Event()
DEFAULT_VOICE_TONE = "Tanja Adelina"

_XTTS_LOCK = threading.Lock()
_XTTS_MODEL: Optional[object] = None
_XTTS_DEVICE: Optional[str] = None
_XTTS_CPU_WARNED = False
_SPEAKER_LOOKUP = {voice.lower(): voice for voice in XTTS_SPEAKERS}


def set_voice_mode_active(active: bool) -> None:
    if active:
        _VOICE_MODE_EVENT.set()
    else:
        _VOICE_MODE_EVENT.clear()


def is_voice_mode_active() -> bool:
    return _VOICE_MODE_EVENT.is_set()


_URL_PATTERN = re.compile(
    r"(https?://\S+|www\.\S+|\b[\w-]+\.(?:com|net|org)\S*|youtu\.be/\S+)",
    re.IGNORECASE,
)


def clean_text_for_tts(text: str) -> str:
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
    if transformers is None:
        raise SpeechEngineUnavailable(
            "transformers kütüphanesi eksik. `pip install transformers` komutunu çalıştırın."
        )

    if hasattr(transformers, "BeamSearchScorer"):
        return

    try:
        from transformers.generation.beam_search import BeamSearchScorer
    except Exception as exc:
        raise SpeechEngineUnavailable(
            "BeamSearchScorer içe aktarılamadı. transformers==4.36.2 sürümünü kurduğunuzdan emin olun."
        ) from exc
    setattr(transformers, "BeamSearchScorer", BeamSearchScorer)


def _ensure_xtts_model() -> object:
    if CoquiTTS is None:
        raise SpeechEngineUnavailable("Coqui TTS kütüphanesi eksik. `pip install TTS` komutunu çalıştırın.")
    if np is None:
        raise SpeechEngineUnavailable("numpy kütüphanesi eksik. `pip install numpy` komutunu çalıştırın.")
    if sd is None:
        raise SpeechEngineUnavailable("sounddevice kütüphanesi eksik. `pip install sounddevice` komutunu çalıştırın.")
    if torch is None:
        raise SpeechEngineUnavailable("PyTorch kütüphanesi eksik. `pip install torch==2.1.0+cu118` komutunu çalıştırın.")

    preferred_device = "cuda" if torch.cuda.is_available() else "cpu"

    global _XTTS_MODEL, _XTTS_DEVICE, _XTTS_CPU_WARNED
    with _XTTS_LOCK:
        if _XTTS_MODEL is None:
            _patch_transformers_beam_search()
            model = CoquiTTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2")
            device_to_use = preferred_device

            if preferred_device == "cuda":
                try:
                    model.to("cuda")
                    LOGGER.info("XTTS modeli GPU üzerinde başlatıldı.")
                except Exception as exc:
                    LOGGER.warning(
                        "XTTS modeli GPU'ya taşınamadı (%s). CUDA kullanılabilir değil, CPU ile devam ediliyor.",
                        exc,
                    )
                    device_to_use = "cpu"

            if device_to_use == "cpu":
                try:
                    model.to("cpu")
                except Exception as exc:
                    raise SpeechEngineUnavailable(
                        "XTTS modeli CPU'da başlatılamadı: %s" % exc
                    ) from exc
                if not _XTTS_CPU_WARNED:
                    LOGGER.warning("CUDA kullanılabilir değil, XTTS CPU üzerinde devam ediyor.")
                    _XTTS_CPU_WARNED = True

            _XTTS_DEVICE = device_to_use
            _XTTS_MODEL = model
        else:
            if preferred_device == "cuda" and _XTTS_DEVICE != "cuda":
                try:
                    _XTTS_MODEL.to("cuda")  # type: ignore[union-attr]
                    _XTTS_DEVICE = "cuda"
                    LOGGER.info("XTTS modeli sonradan GPU'ya taşındı.")
                except Exception as exc:
                    LOGGER.debug("XTTS modelini GPU'ya taşıma girişimi başarısız: %s", exc)
        return _XTTS_MODEL


def speak_xtts(text: str, speaker: str = DEFAULT_VOICE_TONE, lang: str = "tr") -> None:
    cleaned = re.sub(r"[\.,!?;:]", "", text or "")
    if not cleaned:
        return
    model = _ensure_xtts_model()
    resolved_speaker = _resolve_speaker_name(speaker)
    try:
        waveform = model.tts(
            text=cleaned,
            speaker=resolved_speaker,
            language=lang,
            split_sentences=False,
        )
    except Exception as exc:
        raise SpeechEngineUnavailable(f"XTTS sentezi başarısız oldu: {exc}") from exc
    array = np.array(waveform, dtype=np.float32)
    if array.size == 0:
        raise SpeechEngineUnavailable("XTTS boş ses verisi döndürdü.")
    peak = float(np.max(np.abs(array)))
    if peak > 0:
        array = array / peak
    sd.play(array.astype(np.float32), samplerate=24_000)
    sd.wait()


class SpeechEngineUnavailable(RuntimeError):
    pass


@dataclass
class SpeechSynthesizer:
    voice_tone: str = DEFAULT_VOICE_TONE
    voice_language: str = "tr"
    _stop_event: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    _engine_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _active_player: Optional[tuple[Optional[object], Optional[object]]] = field(default=None, init=False, repr=False)
    _xtts_disabled: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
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

        try:
            if self._xtts_disabled:
                LOGGER.warning("XTTS daha önce devre dışı bırakıldı, metin okunamadı: %s", clean_text)
                return
            success = self._speak_xtts(clean_text, signal)
        except SpeechEngineUnavailable as exc:
            self._xtts_disabled = True
            LOGGER.error("XTTS kullanılamıyor: %s", exc)
            return
        except Exception as exc:
            self._xtts_disabled = True
            LOGGER.warning("XTTS sentezi sırasında hata oluştu: %s", exc)
            return
        finally:
            signal.clear()

        if not success:
            LOGGER.warning("XTTS herhangi bir ses üretmedi: %s", clean_text)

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
        try:
            waveform = model.tts(
                text=text,
                speaker=_resolve_speaker_name(self.voice_tone),
                language=self.voice_language,
                split_sentences=False,
            )
        except Exception as exc:
            raise SpeechEngineUnavailable(f"XTTS sentezi başarısız oldu: {exc}") from exc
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
    """Wrapper around the Whisper streaming recogniser."""

    silence_threshold: float = STT_DEFAULT_SILENCE_THRESHOLD
    silence_duration: float = STT_DEFAULT_SILENCE_DURATION
    samplerate: int = STT_DEFAULT_SAMPLERATE
    max_listen_seconds: Optional[float] = None

    def listen(self, timeout: Optional[int] = None) -> str:
        if transcribe_audio is None:
            raise SpeechEngineUnavailable(
                "Whisper tabanlı konuşma tanıma modülü bulunamadı. `pip install openai-whisper sounddevice numpy` komutunu çalıştırın."
            )

        max_duration: Optional[float]
        if self.max_listen_seconds is None:
            max_duration = None
        else:
            max_duration = float(self.max_listen_seconds)

        if timeout is not None:
            timeout_float = float(timeout)
            max_duration = timeout_float if max_duration is None else min(max_duration, timeout_float)

        try:
            text = transcribe_audio(
                threshold=self.silence_threshold,
                silence_duration=self.silence_duration,
                samplerate=self.samplerate,
                timeout=timeout,
                max_duration=max_duration,
            )
        except SpeechToTextError as exc:
            raise SpeechEngineUnavailable(str(exc)) from exc
        return text.strip()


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

