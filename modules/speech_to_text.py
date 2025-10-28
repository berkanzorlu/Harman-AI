"""Streaming speech-to-text utilities powered by Faster-Whisper."""

from __future__ import annotations

import importlib
import json
import logging
import os
import queue
import threading
import time
import wave
from pathlib import Path
from typing import Optional, Tuple

try:  # pragma: no cover - optional dependency
    import numpy as np
except ImportError:  # pragma: no cover - optional dependency
    np = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import sounddevice as sd
except ImportError:  # pragma: no cover - optional dependency
    sd = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from faster_whisper import WhisperModel
    _WHISPER_IMPORT_ERROR: Optional[BaseException] = None
except Exception as exc:  # pragma: no cover - optional dependency
    WhisperModel = None  # type: ignore
    _WHISPER_IMPORT_ERROR = exc

try:  # pragma: no cover - optional dependency
    import ctranslate2
except Exception:  # pragma: no cover - optional dependency
    ctranslate2 = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from webrtc_noise_suppression import WebRtcNs
except Exception:  # pragma: no cover - optional dependency
    WebRtcNs = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import rnnoise
except Exception:  # pragma: no cover - optional dependency
    rnnoise = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import torch
except Exception:  # pragma: no cover - optional dependency
    torch = None  # type: ignore

try:
    from assistant.learning.knowledge import get_storage_root
except Exception:  # pragma: no cover - optional dependency
    get_storage_root = None  # type: ignore

LOGGER = logging.getLogger(__name__)

SAMPLERATE = 16_000
CHANNELS = 1
DEFAULT_SILENCE_THRESHOLD = 0.01
DEFAULT_SILENCE_DURATION = 2.0
DEFAULT_MODEL_ENV = "WHISPER_MODEL_ID"
DEFAULT_COMPUTE_ENV = "WHISPER_COMPUTE_TYPE"
DEFAULT_MODEL_ID = "small-int8"
GPU_COMPUTE_TYPE = "float16"
RAW_AUDIO_FILENAME = "mic.wav"
CLEAN_AUDIO_FILENAME = "cleaned_mic.wav"
_WEBRTC_INFO_LOGGED = False
_RNNOISE_INFO_LOGGED = False
_MIN_DYNAMIC_THRESHOLD = 0.015
_SPEECH_START_WINDOW_SEC = 0.25

_MODEL_LOCK = threading.Lock()
_WHISPER_MODEL: Optional[Tuple[str, str, str, object]] = None


class SpeechToTextError(RuntimeError):
    """Raised when the streaming recogniser cannot operate."""


def _try_recover_faster_whisper() -> None:
    """Attempt to recover from Windows DLL resolution issues for Faster-Whisper."""

    global WhisperModel, _WHISPER_IMPORT_ERROR

    if WhisperModel is not None or _WHISPER_IMPORT_ERROR is None:
        return

    message = str(_WHISPER_IMPORT_ERROR)
    if os.name != "nt" or "DLL load failed" not in message:
        return

    candidate_dirs: set[Path] = set()

    try:
        spec = importlib.util.find_spec("ctranslate2")
    except Exception as exc:  # pragma: no cover - best effort
        LOGGER.debug("ctranslate2 bulunamadı: %s", exc)
    else:
        if spec and spec.origin:
            base_dir = Path(spec.origin).resolve().parent
            candidate_dirs.update({base_dir, base_dir / "lib"})

    try:
        fw_spec = importlib.util.find_spec("faster_whisper")
    except Exception as exc:  # pragma: no cover - best effort
        LOGGER.debug("faster_whisper bulunamadı: %s", exc)
        fw_spec = None

    if fw_spec and fw_spec.origin:
        fw_dir = Path(fw_spec.origin).resolve().parent
        candidate_dirs.update({fw_dir, fw_dir / "lib"})

    added = False
    for directory in candidate_dirs:
        if not directory.exists():
            continue
        try:
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(directory))
            os.environ["PATH"] = f"{directory}{os.pathsep}" + os.environ.get("PATH", "")
            added = True
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.debug("DLL dizini eklenemedi (%s): %s", directory, exc)

    if not added:
        return

    try:
        module = importlib.import_module("faster_whisper")
        WhisperModel = module.WhisperModel  # type: ignore[attr-defined]
        _WHISPER_IMPORT_ERROR = None
        LOGGER.info("Windows için Faster-Whisper DLL yolu güncellendi ve yeniden yüklendi.")
    except Exception as exc:  # pragma: no cover - runtime guard
        _WHISPER_IMPORT_ERROR = exc
        LOGGER.warning("Faster-Whisper yeniden yüklenemedi: %s", exc)


def _resolve_model_id() -> str:
    """Return the configured Whisper model identifier."""

    env_model = os.environ.get(DEFAULT_MODEL_ENV, "").strip()
    if not env_model:
        env_model = os.environ.get("OPENAI_WHISPER_MODEL", "").strip()
    return env_model or DEFAULT_MODEL_ID


def _suggest_compute_type(device: str, model_id: str) -> str:
    lowered = model_id.lower()
    if device == "cuda":
        if "int8" in lowered:
            return "int8_float16"
        return "float16"
    if "int8" in lowered:
        return "int8"
    return "int16"


def _load_whisper_model() -> Tuple[str, str, str, object]:
    """Load (or reuse) the Faster-Whisper model with sensible fallbacks."""

    if WhisperModel is None:  # pragma: no cover - optional dependency
        _try_recover_faster_whisper()
    if WhisperModel is None:  # pragma: no cover - optional dependency
        detail = ""
        if '_WHISPER_IMPORT_ERROR' in globals() and _WHISPER_IMPORT_ERROR is not None:
            detail = f" ({_WHISPER_IMPORT_ERROR})"
        raise SpeechToTextError(
            "faster-whisper kütüphanesi eksik veya yüklenemedi. `pip install faster-whisper` komutunu çalıştırın"
            f" ve CTranslate2/ffmpeg kurulumunu doğrulayın.{detail}"
        )

    if ctranslate2 is None:
        raise SpeechToTextError(
            "CTranslate2 kütüphanesi bulunamadı. `pip install ctranslate2` komutunu çalıştırın."
        )

    cuda_devices = 0
    try:  # pragma: no cover - runtime environment check
        cuda_devices = ctranslate2.get_device_count(device="cuda")  # type: ignore[attr-defined]
    except Exception:  # pragma: no cover - best effort
        if torch is not None and hasattr(torch, "cuda"):
            cuda_devices = torch.cuda.device_count()

    if cuda_devices <= 0:
        raise SpeechToTextError(
            "CUDA kullanılabilir değil. Faster-Whisper için CUDA destekli bir GPU ve sürücü kurulumunu doğrulayın."
        )

    model_id = _resolve_model_id()
    compute_override = os.environ.get(DEFAULT_COMPUTE_ENV, "").strip()

    global _WHISPER_MODEL
    with _MODEL_LOCK:
        if _WHISPER_MODEL is not None:
            cached_model_id, cached_device, cached_compute, cached_model = _WHISPER_MODEL
            if cached_model_id == model_id and cached_device == "cuda":
                return _WHISPER_MODEL

        compute_type = compute_override or GPU_COMPUTE_TYPE
        LOGGER.info(
            "🔎 Yükleniyor: Faster-Whisper modeli %s (CUDA, compute=%s)",
            model_id,
            compute_type,
        )
        try:
            cuda_count = ctranslate2.get_device_count(device="cuda")  # type: ignore[attr-defined]
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("CTranslate2 CUDA cihaz sayısı alınamadı: %s", exc)
            cuda_count = cuda_devices
        LOGGER.info("[INFO] Speech Recognition: CUDA cihaz sayısı: %s", cuda_count)
        print(f"CUDA devices: {cuda_count}")
        fallback_candidates = [compute_type]
        if compute_type == "int8_float16":
            fallback_candidates.append("int8")
        elif compute_type == "float16":
            fallback_candidates.append("float32")
        else:
            fallback_candidates.append("float32")

        last_error: Optional[BaseException] = None
        selected_type: Optional[str] = None
        for candidate in fallback_candidates:
            try:
                model = WhisperModel(model_id, device="cuda", compute_type=candidate)
            except Exception as exc:  # pragma: no cover - runtime guard
                last_error = exc
                LOGGER.warning(
                    "Whisper modeli %s compute tipiyle başlatılamadı: %s", candidate, exc
                )
                continue
            selected_type = candidate
            break

        if selected_type is None:
            raise SpeechToTextError(
                "Whisper modeli GPU üzerinde başlatılamadı. CUDA kurulumunuzu ve faster-whisper sürümünü kontrol edin."
            ) from last_error

        compute_type = selected_type
        _WHISPER_MODEL = (model_id, "cuda", compute_type, model)
        LOGGER.info("[INFO] Speech Recognition: Faster-Whisper GPU mode aktif")
        print(f"✅ Faster-Whisper GPU modu aktif (compute={compute_type})")
        return _WHISPER_MODEL


def _rms(samples: "np.ndarray") -> float:
    return float(np.sqrt(np.mean(np.square(samples), dtype=float)))


def _default_temp_dir() -> Path:
    if os.getenv("HARMAN_TEMP_DIR"):
        base = Path(os.getenv("HARMAN_TEMP_DIR")).expanduser()
    else:
        if os.name == "nt":
            base = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "HarmanAI" / "temp"
        else:
            if get_storage_root is not None:
                base = get_storage_root() / "temp"
            else:
                base = Path.home() / ".harman" / "temp"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _force_cleaning_enabled() -> bool:
    override = os.getenv("HARMAN_FORCE_STT_CLEAN", "").strip().lower()
    if override in {"1", "true", "yes", "on"}:
        return True
    if override in {"0", "false", "no", "off"}:
        return False

    config_value = False
    try:
        if get_storage_root is not None:
            config_path = get_storage_root() / "config.json"
        else:
            config_path = _default_temp_dir().parent / "config.json"
        if config_path.exists():
            payload = json.loads(config_path.read_text(encoding="utf-8"))
            section = payload.get("speech_to_text")
            if isinstance(section, dict):
                config_value = bool(section.get("force_cleaning", False))
    except Exception:  # pragma: no cover - best effort
        config_value = False

    return config_value


def _write_wav(path: Path, samples: "np.ndarray", samplerate: int = SAMPLERATE) -> None:
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(samplerate)
        wav_file.writeframes(pcm.tobytes())


def _read_wav(path: Path) -> Tuple[int, "np.ndarray"]:
    with wave.open(str(path), "rb") as wav_file:
        samplerate = wav_file.getframerate()
        sample_width = wav_file.getsampwidth()
        nframes = wav_file.getnframes()
        raw = wav_file.readframes(nframes)
    if sample_width != 2:
        data = np.frombuffer(raw, dtype=np.int16)
    else:
        data = np.frombuffer(raw, dtype=np.int16)
    if data.size == 0:
        return samplerate, np.array([], dtype=np.float32)
    return samplerate, (data.astype(np.float32) / 32768.0)


def preprocess_audio(file_path: Path, *, output_path: Optional[Path] = None, force: bool = False) -> Path:
    if np is None:
        return file_path

    output = output_path or file_path
    try:
        samplerate, samples = _read_wav(file_path)
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.warning("Ön işleme için ses dosyası okunamadı: %s", exc)
        return file_path

    if samples.size == 0:
        return file_path

    cleaned = np.array(samples, copy=True)
    cleaning_performed = False

    global _WEBRTC_INFO_LOGGED, _RNNOISE_INFO_LOGGED

    if WebRtcNs is not None:
        try:
            ns = WebRtcNs(sample_rate=samplerate)
            frame_length = getattr(ns, "frame_length", lambda: 480)()
            try:
                frame_length = int(frame_length)
            except Exception:
                frame_length = 480
            if frame_length <= 0:
                frame_length = 480
            processed_frames: list[np.ndarray] = []
            for index in range(0, cleaned.shape[0], frame_length):
                chunk = cleaned[index : index + frame_length]
                if chunk.shape[0] < frame_length:
                    padding = np.zeros(frame_length - chunk.shape[0], dtype=chunk.dtype)
                    chunk = np.concatenate([chunk, padding])
                if hasattr(ns, "process"):
                    result = ns.process(chunk)
                elif hasattr(ns, "process_stream"):
                    result = ns.process_stream(chunk)
                else:
                    result = chunk
                processed_frames.append(np.asarray(result, dtype=np.float32)[: chunk.shape[0]])
            if processed_frames:
                cleaned = np.concatenate(processed_frames)[: cleaned.shape[0]]
                cleaning_performed = True
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("WebRTC gürültü giderme başarısız: %s", exc)
    else:
        if not _WEBRTC_INFO_LOGGED:
            LOGGER.info("WebRTC tabanlı gürültü giderme modülü bulunamadı; RNNoise yedeği değerlendirilecek.")
            _WEBRTC_INFO_LOGGED = True

    if not cleaning_performed and rnnoise is not None:
        try:
            denoiser = rnnoise.RNNoise()
            frame = getattr(denoiser, "frame_size", 480)
            processed_frames = []
            for index in range(0, cleaned.shape[0], frame):
                chunk = cleaned[index : index + frame]
                if chunk.shape[0] < frame:
                    padding = np.zeros(frame - chunk.shape[0], dtype=chunk.dtype)
                    chunk = np.concatenate([chunk, padding])
                result = denoiser.filter(chunk.astype(np.float32)) if hasattr(denoiser, "filter") else denoiser.process_frame(chunk.astype(np.float32))
                processed_frames.append(np.asarray(result, dtype=np.float32)[: chunk.shape[0]])
            if processed_frames:
                cleaned = np.concatenate(processed_frames)[: cleaned.shape[0]]
                cleaning_performed = True
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.warning("RNNoise gürültü giderme başarısız: %s", exc)
    elif rnnoise is None:
        if not _RNNOISE_INFO_LOGGED:
            LOGGER.info("RNNoise modülü bulunamadı; temel normalizasyon uygulanacak.")
            _RNNOISE_INFO_LOGGED = True

    # Basit yankı azaltma filtresi (IIR)
    if cleaned.size:
        alpha = 0.6
        echo_reduced = np.copy(cleaned)
        for i in range(1, echo_reduced.shape[0]):
            echo_reduced[i] = cleaned[i] - alpha * cleaned[i - 1]
        cleaned = echo_reduced

        # Normalizasyon
        mean = float(np.mean(cleaned))
        cleaned = cleaned - mean
        peak = float(np.max(np.abs(cleaned)))
        if peak > 0:
            cleaned = cleaned / peak

    try:
        _write_wav(output, cleaned, samplerate)
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.warning("Temizlenmiş ses yazılamadı: %s", exc)
        return file_path

    if cleaning_performed or force:
        LOGGER.info("🎧 Gürültü ve eko temizleme aktif")

    return output


def listen_until_silence(
    *,
    threshold: float = DEFAULT_SILENCE_THRESHOLD,
    silence_duration: float = DEFAULT_SILENCE_DURATION,
    samplerate: int = SAMPLERATE,
    channels: int = CHANNELS,
    timeout: Optional[float] = None,
    max_duration: Optional[float] = None,
) -> "np.ndarray":
    """Capture microphone audio until silence is detected."""

    if sd is None:  # pragma: no cover - optional dependency
        raise SpeechToTextError(
            "sounddevice kütüphanesi eksik. `pip install sounddevice` komutunu çalıştırın."
        )
    if np is None:  # pragma: no cover - optional dependency
        raise SpeechToTextError("numpy kütüphanesi eksik. `pip install numpy` komutunu çalıştırın.")

    silence_duration = max(2.0, silence_duration)

    buffer: list["np.ndarray"] = []
    audio_queue: "queue.Queue[np.ndarray]" = queue.Queue()
    recording = True
    silent_time = 0.0
    heard_audio = False
    frame_length = max(1, int(samplerate * 0.02))
    frame_seconds = frame_length / float(samplerate)
    start_time = time.monotonic()
    speech_duration = 0.0
    noise_floor = max(threshold * 0.5, _MIN_DYNAMIC_THRESHOLD / 2)
    effective_threshold = max(threshold, _MIN_DYNAMIC_THRESHOLD)

    def _callback(indata, frames, time_info, status):  # type: ignore[override]
        nonlocal recording
        if status:
            LOGGER.debug("InputStream status: %s", status)
        if not recording:
            raise sd.CallbackStop()  # pragma: no cover - stream shutdown
        audio_queue.put(indata.copy())

    LOGGER.info("🎤 Dinleniyor... (sessizlik algılanınca duracak)")

    with sd.InputStream(
        callback=_callback,
        channels=channels,
        samplerate=samplerate,
        blocksize=frame_length,
        dtype="float32",
    ):
        while True:
            try:
                chunk = audio_queue.get(timeout=timeout or 0.1)
            except queue.Empty:
                if max_duration is not None and (time.monotonic() - start_time) > max_duration:
                    LOGGER.debug("Maksimum dinleme süresi aşıldı (%.2fs)", max_duration)
                    recording = False
                    break
                continue

            if chunk.size == 0:
                continue

            samples = chunk.reshape(-1)
            buffer.append(samples)

            rms = _rms(samples)

            # Gürültü tabanını güncelle (yalnızca düşük enerji durumlarında)
            if rms < effective_threshold:
                noise_floor = 0.9 * noise_floor + 0.1 * rms
            effective_threshold = max(threshold, noise_floor * 3.5, _MIN_DYNAMIC_THRESHOLD)

            if rms >= effective_threshold:
                speech_duration += frame_seconds
                if speech_duration >= _SPEECH_START_WINDOW_SEC:
                    heard_audio = True
                silent_time = 0.0
            else:
                if heard_audio:
                    silent_time += len(samples) / samplerate
                    if silent_time >= silence_duration:
                        LOGGER.debug("Sessizlik eşiği aşıldı: %.2fs", silent_time)
                        recording = False
                        break
                else:
                    # Konuşma henüz başlamadıysa süreyi yavaşça azalt
                    speech_duration = max(0.0, speech_duration - frame_seconds)

            if max_duration is not None and (time.monotonic() - start_time) > max_duration:
                LOGGER.debug("Maksimum dinleme süresi aşıldı (%.2fs)", max_duration)
                recording = False
                break

    recording = False

    if not buffer:
        return np.array([], dtype=np.float32)

    audio = np.concatenate(buffer).astype(np.float32)
    return audio


def transcribe_audio(
    *,
    threshold: float = DEFAULT_SILENCE_THRESHOLD,
    silence_duration: float = DEFAULT_SILENCE_DURATION,
    samplerate: int = SAMPLERATE,
    timeout: Optional[float] = None,
    max_duration: Optional[float] = None,
    language: str = "tr",
) -> str:
    """Capture speech and return the recognised transcription."""

    if np is None:
        raise SpeechToTextError("numpy kütüphanesi eksik. `pip install numpy` komutunu çalıştırın.")

    audio = listen_until_silence(
        threshold=threshold,
        silence_duration=silence_duration,
        samplerate=samplerate,
        timeout=timeout,
        max_duration=max_duration,
    )

    if audio.size == 0:
        LOGGER.info("🗣️ Algılanan konuşma: (boş)")
        return ""

    temp_dir = _default_temp_dir()
    raw_path = temp_dir / RAW_AUDIO_FILENAME
    cleaned_path = temp_dir / CLEAN_AUDIO_FILENAME

    try:
        _write_wav(raw_path, audio, samplerate)
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.warning("Mikrofon kaydı diske yazılamadı: %s", exc)
        raw_path = temp_dir / RAW_AUDIO_FILENAME

    use_cleaning = _force_cleaning_enabled()
    cleaned_audio_path = preprocess_audio(raw_path, output_path=cleaned_path, force=use_cleaning)

    LOGGER.info("🧠 Ses metne dönüştürülüyor...")
    model_id, device, compute_type, model = _load_whisper_model()

    try:
        segments, info = model.transcribe(
            str(cleaned_audio_path),
            language=language,
            vad_filter=False,
        )
    except Exception as exc:  # pragma: no cover - runtime guard
        raise SpeechToTextError(
            "Whisper transkripsiyonu başarısız: %s. Model kimliği: %s" % (exc, model_id)
        ) from exc

    pieces = [segment.text.strip() for segment in segments if getattr(segment, "text", "").strip()]
    text = " ".join(pieces).strip()
    if text:
        LOGGER.info("🗣️ Türkçe konuşma algılandı")
    LOGGER.info(
        "🗣️ Algılanan konuşma: %s (cihaz=%s, compute=%s)",
        text,
        device,
        compute_type,
    )
    return text


__all__ = [
    "SpeechToTextError",
    "listen_until_silence",
    "transcribe_audio",
]
