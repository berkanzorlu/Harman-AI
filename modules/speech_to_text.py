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
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, Iterable, Optional, Tuple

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
    import torch
except Exception:  # pragma: no cover - optional dependency
    torch = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import webrtcvad
except Exception:  # pragma: no cover - optional dependency
    webrtcvad = None  # type: ignore

try:
    from assistant.learning.knowledge import get_storage_root
except Exception:  # pragma: no cover - optional dependency
    get_storage_root = None  # type: ignore

from modules.speech.audio_filter import process_audio

LOGGER = logging.getLogger(__name__)

SAMPLERATE = 16_000
CHANNELS = 1
DEFAULT_SILENCE_THRESHOLD = 0.01
DEFAULT_SILENCE_DURATION = 1.5
DEFAULT_MODEL_ENV = "WHISPER_MODEL_ID"
DEFAULT_COMPUTE_ENV = "WHISPER_COMPUTE_TYPE"
DEFAULT_MODEL_ID = "small"
GPU_COMPUTE_TYPE = "int8"
RAW_AUDIO_FILENAME = "mic.wav"
CLEAN_AUDIO_FILENAME = "cleaned_mic.wav"
_MIN_DYNAMIC_THRESHOLD = 0.015
_SPEECH_START_WINDOW_SEC = 0.5
_MIN_PHONEME_WINDOW_SEC = 0.5
_MIC_IDLE_ABORT_SEC = 2.0
_VAD_SILENCE_THRESHOLD = 0.6
_VAD_SILENCE_DURATION_SEC = 1.5
_VAD_FRAME_MS = 30

_DEFAULT_VAD_SETTINGS: Dict[str, float] = {
    "sample_rate": float(SAMPLERATE),
    "frame_ms": float(_VAD_FRAME_MS),
    "min_speech_duration_ms": 500.0,
    "min_phoneme_length_ms": _MIN_PHONEME_WINDOW_SEC * 1000.0,
    "silence_duration_ms": _VAD_SILENCE_DURATION_SEC * 1000.0,
    "silence_threshold": _VAD_SILENCE_THRESHOLD,
    "silence_threshold_min": 0.3,
    "silence_threshold_max": 0.6,
    "adaptive_threshold": 1.0,
    "mode": 2.0,
}

_MODEL_LOCK = threading.Lock()
_WHISPER_MODEL: Optional[Tuple[str, str, str, object]] = None

_MIC_LOCK = threading.Lock()
_MICROPHONE_ACTIVE = False
_SYNTHESIZER_LOCK = threading.Lock()
_SPEAKER_ACTIVE = threading.Event()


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


def _iter_config_payloads() -> Iterable[Dict[str, object]]:
    """Yield configuration payloads from bundled and user settings."""

    base = Path(__file__).resolve().parents[1] / "assistant" / "config" / "settings.json"
    candidates = [base]

    if get_storage_root is not None:
        candidates.append(get_storage_root() / "config.json")

    harman_home = os.getenv("HARMAN_HOME")
    if harman_home:
        candidates.append(Path(harman_home).expanduser() / "config.json")

    seen: set[Path] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except Exception:
            continue
        if resolved in seen or not resolved.exists():
            continue
        seen.add(resolved)
        try:
            data = json.loads(resolved.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, dict):
            yield data


def _extract_stt_option(payload: Dict[str, object], key: str) -> Optional[str]:
    def _normalise(value: object) -> Optional[str]:
        if isinstance(value, str) and value.strip():
            return value.strip()
        return None

    audio_section = payload.get("audio") if isinstance(payload.get("audio"), dict) else None
    if isinstance(audio_section, dict):
        stt_section = audio_section.get("speech_to_text")
        if isinstance(stt_section, dict):
            value = _normalise(stt_section.get(key))
            if value:
                return value

    stt_root = payload.get("speech_to_text")
    if isinstance(stt_root, dict):
        value = _normalise(stt_root.get(key))
        if value:
            return value

    settings_section = payload.get("settings")
    if isinstance(settings_section, dict):
        value = _normalise(settings_section.get(f"speech_to_text_{key}"))
        if value:
            return value
    return None


def _resolve_vad_settings() -> Dict[str, float]:
    settings = dict(_DEFAULT_VAD_SETTINGS)
    for payload in _iter_config_payloads():
        audio_section = payload.get("audio")
        if not isinstance(audio_section, dict):
            continue
        vad_section = audio_section.get("vad")
        if not isinstance(vad_section, dict):
            continue
        for key, default in list(settings.items()):
            value = vad_section.get(key)
            if isinstance(value, (int, float)):
                settings[key] = float(value)
            elif isinstance(value, bool):
                settings[key] = 1.0 if value else 0.0
            elif isinstance(value, str):
                try:
                    settings[key] = float(value)
                except ValueError:
                    continue
    return settings


def set_microphone_active(active: bool) -> None:
    with _MIC_LOCK:
        global _MICROPHONE_ACTIVE
        _MICROPHONE_ACTIVE = bool(active)


def is_microphone_active() -> bool:
    with _MIC_LOCK:
        return _MICROPHONE_ACTIVE


def set_synthesizer_active(active: bool) -> None:
    with _SYNTHESIZER_LOCK:
        if active:
            _SPEAKER_ACTIVE.set()
        else:
            _SPEAKER_ACTIVE.clear()


def is_synthesizer_active() -> bool:
    return _SPEAKER_ACTIVE.is_set()


def _resolve_model_id() -> str:
    """Return the configured Whisper model identifier."""

    env_model = os.environ.get(DEFAULT_MODEL_ENV, "").strip()
    if not env_model:
        env_model = os.environ.get("OPENAI_WHISPER_MODEL", "").strip()
    if env_model:
        return env_model

    for payload in _iter_config_payloads():
        value = _extract_stt_option(payload, "model_id")
        if value:
            return value

    return DEFAULT_MODEL_ID


def _resolve_compute_type(device: str) -> str:
    env_value = os.environ.get(DEFAULT_COMPUTE_ENV, "").strip()
    if env_value:
        return env_value

    for payload in _iter_config_payloads():
        value = _extract_stt_option(payload, "compute_type")
        if value:
            return value

    if device == "cuda":
        return GPU_COMPUTE_TYPE
    return "float32"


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

    model_id = _resolve_model_id()
    target_device = "cuda" if cuda_devices > 0 else "cpu"
    target_compute = _resolve_compute_type(target_device)

    global _WHISPER_MODEL
    with _MODEL_LOCK:
        if _WHISPER_MODEL is not None:
            cached_model_id, cached_device, cached_compute, cached_model = _WHISPER_MODEL
            if cached_model_id == model_id and cached_device == target_device:
                if cached_device == "cuda":
                    if cached_compute == target_compute or (
                        target_compute.lower() == "int8" and cached_compute.lower() == "float16"
                    ):
                        return _WHISPER_MODEL
                else:
                    return _WHISPER_MODEL

        model = None
        compute_type = target_compute

        if target_device == "cuda":
            LOGGER.info(
                "🔎 Yükleniyor: Faster-Whisper modeli %s (CUDA, compute=%s)",
                model_id,
                compute_type,
            )
            try:
                cuda_count = ctranslate2.get_device_count(device="cuda")  # type: ignore[attr-defined]
            except Exception as exc:  # pragma: no cover - runtime guard
                cuda_count = cuda_devices
                LOGGER.warning("CTranslate2 CUDA cihaz sayısı alınamadı: %s", exc)
            LOGGER.info("[INFO] Speech Recognition: CUDA cihaz sayısı: %s", cuda_count)
            print(f"CUDA devices: {cuda_count}")

            gpu_candidates = [compute_type]
            if compute_type.lower() != "float16":
                gpu_candidates.append("float16")

            last_gpu_error: Optional[BaseException] = None
            for candidate in gpu_candidates:
                try:
                    model = WhisperModel(model_id, device="cuda", compute_type=candidate)
                except Exception as exc:  # pragma: no cover - runtime guard
                    last_gpu_error = exc
                    LOGGER.warning(
                        "Whisper modeli compute_type=%s ile başlatılamadı: %s", candidate, exc
                    )
                    continue
                compute_type = candidate
                LOGGER.info("✅ Whisper GPU %s modunda çalışıyor", candidate)
                print(f"✅ Whisper GPU {candidate} modunda çalışıyor")
                break

            if model is None:
                LOGGER.warning(
                    "⚠️ GPU tipi desteklenmedi (%s); CPU float32 moduna geçiliyor",
                    last_gpu_error,
                )

        if model is None:
            LOGGER.warning("⚠️ GPU desteklenmedi, CPU float32 moduna geçildi")
            print("⚠️ GPU desteklenmedi, CPU float32 moduna geçildi")
            try:
                model = WhisperModel(model_id, device="cpu", compute_type="float32")
            except Exception as exc:  # pragma: no cover - runtime guard
                raise SpeechToTextError(
                    "Whisper modeli CPU üzerinde başlatılamadı. faster-whisper kurulumunu doğrulayın."
                ) from exc
            compute_type = "float32"
            target_device = "cpu"

        _WHISPER_MODEL = (model_id, target_device, compute_type, model)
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


def preprocess_audio(
    file_path: Path,
    *,
    output_path: Optional[Path] = None,
    force: bool = False,
) -> Optional[Path]:
    if np is None:
        return file_path if force else None

    output = output_path or file_path
    try:
        samplerate, samples = _read_wav(file_path)
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.warning("Ön işleme için ses dosyası okunamadı: %s", exc)
        return file_path if force else None

    if samples.size == 0:
        return file_path if force else None
    filtered = process_audio(samples, samplerate)
    if filtered is None:
        if not force:
            return None
        cleaned = samples.astype(np.float32)
    else:
        cleaned = filtered.astype(np.float32)

    try:
        _write_wav(output, cleaned, samplerate)
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.warning("Temizlenmiş ses yazılamadı: %s", exc)
        return file_path if force else None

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

    vad_settings = _resolve_vad_settings()
    configured_rate = int(round(vad_settings.get("sample_rate", samplerate)))
    if configured_rate > 0:
        samplerate = configured_rate

    frame_ms = max(10.0, float(vad_settings.get("frame_ms", _VAD_FRAME_MS)))
    frame_length = max(1, int(round(samplerate * (frame_ms / 1000.0))))
    if frame_length % 2 != 0:
        frame_length += 1
    frame_seconds = frame_length / float(samplerate)

    min_speech_sec = max(
        _SPEECH_START_WINDOW_SEC,
        float(vad_settings.get("min_speech_duration_ms", _SPEECH_START_WINDOW_SEC * 1000.0)) / 1000.0,
    )
    min_phoneme_sec = max(
        _MIN_PHONEME_WINDOW_SEC,
        float(vad_settings.get("min_phoneme_length_ms", _MIN_PHONEME_WINDOW_SEC * 1000.0)) / 1000.0,
    )
    silence_duration = max(
        silence_duration,
        float(vad_settings.get("silence_duration_ms", _VAD_SILENCE_DURATION_SEC * 1000.0)) / 1000.0,
    )
    threshold_min = max(
        _MIN_DYNAMIC_THRESHOLD,
        float(vad_settings.get("silence_threshold_min", 0.3)),
    )
    threshold_max = max(
        threshold_min,
        float(vad_settings.get("silence_threshold_max", 0.6)),
    )
    base_threshold = max(threshold, threshold_min, _MIN_DYNAMIC_THRESHOLD)
    adaptive_enabled = vad_settings.get("adaptive_threshold", 1.0) >= 0.5
    vad_silence_scale = float(vad_settings.get("silence_threshold", _VAD_SILENCE_THRESHOLD))
    vad_mode = int(round(vad_settings.get("mode", 2.0)))

    vad_instance: Optional[Any]
    if webrtcvad is not None:
        try:
            vad_instance = webrtcvad.Vad(vad_mode)
        except Exception as exc:  # pragma: no cover - runtime guard
            LOGGER.debug("WebRTC VAD başlatılamadı: %s", exc)
            vad_instance = None
    else:
        vad_instance = None

    buffer: list["np.ndarray"] = []
    pre_speech: Deque["np.ndarray"] = deque(
        maxlen=max(3, int((min_phoneme_sec + 0.2) / frame_seconds))
    )
    audio_queue: "queue.Queue[np.ndarray]" = queue.Queue()
    recording = True
    heard_audio = False
    silent_time = 0.0
    speech_duration = 0.0
    phoneme_run = 0.0
    idle_silence = 0.0
    last_voice_time: Optional[float] = None
    noise_floor = max(threshold_min * 0.5, base_threshold * 0.5)
    effective_threshold = base_threshold
    start_time = time.monotonic()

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

            now = time.monotonic()

            if max_duration is not None and (now - start_time) > max_duration:
                LOGGER.debug("Maksimum dinleme süresi aşıldı (%.2fs)", max_duration)
                recording = False
                break

            if is_synthesizer_active():
                buffer.clear()
                pre_speech.clear()
                heard_audio = False
                silent_time = 0.0
                speech_duration = 0.0
                phoneme_run = 0.0
                idle_silence = 0.0
                last_voice_time = None
                time.sleep(0.05)
                continue

            if not is_microphone_active():
                buffer.clear()
                pre_speech.clear()
                heard_audio = False
                silent_time = 0.0
                speech_duration = 0.0
                phoneme_run = 0.0
                idle_silence = 0.0
                last_voice_time = None
                continue

            samples = chunk.reshape(-1).astype(np.float32)
            pre_speech.append(samples.copy())
            rms = _rms(samples)

            if adaptive_enabled:
                noise_floor = (0.9 * noise_floor) + (0.1 * rms)
                noise_floor = max(_MIN_DYNAMIC_THRESHOLD, min(noise_floor, threshold_max))
                if threshold_max > _MIN_DYNAMIC_THRESHOLD:
                    ratio = min(1.0, noise_floor / max(threshold_max, _MIN_DYNAMIC_THRESHOLD))
                else:
                    ratio = 0.0
                dynamic_threshold = threshold_min + (threshold_max - threshold_min) * ratio
            else:
                dynamic_threshold = threshold_min

            effective_threshold = max(base_threshold, dynamic_threshold, _MIN_DYNAMIC_THRESHOLD)
            effective_threshold *= vad_silence_scale if vad_silence_scale > 1.0 else 1.0

            voice_detected = rms >= effective_threshold

            if not voice_detected and vad_instance is not None:
                pcm = (samples * 32767.0).astype(np.int16)
                frame_bytes = pcm.tobytes()
                expected = frame_length * 2
                if len(frame_bytes) >= expected:
                    try:
                        voice_detected = vad_instance.is_speech(frame_bytes[:expected], samplerate)
                    except Exception as exc:  # pragma: no cover - runtime guard
                        LOGGER.debug("WebRTC VAD değerlendirmesi başarısız: %s", exc)
                        vad_instance = None

            if voice_detected:
                idle_silence = 0.0
                phoneme_run += frame_seconds
                speech_duration += frame_seconds
                silent_time = 0.0
                last_voice_time = now

                if not heard_audio and phoneme_run >= min_phoneme_sec:
                    heard_audio = True
                    buffer.extend(pre_speech)
                    pre_speech.clear()
                    continue

                if heard_audio:
                    buffer.append(samples)
                continue

            phoneme_run = max(0.0, phoneme_run - frame_seconds)

            if not heard_audio:
                speech_duration = max(0.0, speech_duration - frame_seconds)
                idle_silence += frame_seconds
                if idle_silence >= _MIC_IDLE_ABORT_SEC:
                    buffer.clear()
                    break
                continue

            buffer.append(samples)
            idle_silence += frame_seconds
            silent_time += frame_seconds
            time_since_last_voice = (
                now - last_voice_time if last_voice_time is not None else silent_time
            )
            if time_since_last_voice < silence_duration:
                continue
            if silent_time >= silence_duration:
                recording = False
                break

    recording = False

    if not buffer or not heard_audio:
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

    while is_synthesizer_active():
        time.sleep(0.05)

    vad_settings = _resolve_vad_settings()
    configured_rate = int(round(vad_settings.get("sample_rate", samplerate)))
    if configured_rate > 0:
        samplerate = configured_rate

    previous_state = is_microphone_active()
    set_microphone_active(True)
    try:
        audio = listen_until_silence(
            threshold=threshold,
            silence_duration=silence_duration,
            samplerate=samplerate,
            timeout=timeout,
            max_duration=max_duration,
        )
    finally:
        set_microphone_active(previous_state)

    if audio.size == 0:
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
    if cleaned_audio_path is None:
        return ""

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
    "set_microphone_active",
    "is_microphone_active",
    "set_synthesizer_active",
    "is_synthesizer_active",
]
