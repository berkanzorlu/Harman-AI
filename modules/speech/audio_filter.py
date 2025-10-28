import ctypes
import logging
from pathlib import Path
from typing import Optional

import numpy as np

try:
    import rnnoise
except Exception:  # pragma: no cover
    rnnoise = None  # type: ignore

try:
    import noisereduce as nr
except Exception:  # pragma: no cover
    nr = None  # type: ignore

try:
    from webrtc_audio_processing import AudioProcessing
except Exception:  # pragma: no cover
    AudioProcessing = None  # type: ignore

try:
    import webrtcvad
except Exception:  # pragma: no cover
    webrtcvad = None  # type: ignore

LOGGER = logging.getLogger(__name__)

_RNNOISE_DLL: Optional[ctypes.CDLL] = None
_RNNOISE_STATE: Optional[object] = None
_RNNOISE_FRAME = 480
_VAD_INSTANCE: Optional[webrtcvad.Vad] = None if webrtcvad else None
_ECHO_PROCESSOR: Optional[AudioProcessing] = None if AudioProcessing else None
_FALLBACK_WARNED = False


def _warn_basic_filtering() -> None:
    global _FALLBACK_WARNED
    if _FALLBACK_WARNED:
        return
    _FALLBACK_WARNED = True
    LOGGER.warning("[UYARI] RNNoise veya WebRTC modulleri bulunamadi, temel filtreleme uygulanacak.")


def _load_rnnoise_dll() -> Optional[ctypes.CDLL]:
    global _RNNOISE_DLL
    if _RNNOISE_DLL is not None:
        return _RNNOISE_DLL
    dll_path = Path(__file__).resolve().parent / "libs" / "rnnoise.dll"
    if not dll_path.exists():
        return None
    try:
        _RNNOISE_DLL = ctypes.CDLL(str(dll_path))
    except OSError as exc:  # pragma: no cover
        LOGGER.debug("RNNoise DLL yüklenemedi: %s", exc)
        _RNNOISE_DLL = None
    return _RNNOISE_DLL


def _ensure_rnnoise_state() -> Optional[object]:
    global _RNNOISE_STATE
    if _RNNOISE_STATE is not None:
        return _RNNOISE_STATE
    if rnnoise is not None:
        try:
            _RNNOISE_STATE = rnnoise.RNNoise()  # type: ignore[attr-defined]
            return _RNNOISE_STATE
        except Exception as exc:  # pragma: no cover
            LOGGER.debug("rnnoise modülü kullanılamıyor: %s", exc)
    lib = _load_rnnoise_dll()
    if lib is None:
        return None
    try:
        lib.rnnoise_create.restype = ctypes.c_void_p
        lib.rnnoise_process_frame.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
        ]
        state = lib.rnnoise_create(None)
    except Exception as exc:  # pragma: no cover
        LOGGER.debug("RNNoise DLL başlatılamadı: %s", exc)
        return None

    class _DllWrapper:
        def __init__(self, handle: int, library: ctypes.CDLL):
            self.handle = handle
            self.library = library

        def filter(self, frame: np.ndarray) -> np.ndarray:
            buffer_in = (ctypes.c_float * _RNNOISE_FRAME)(*frame.astype(np.float32))
            buffer_out = (ctypes.c_float * _RNNOISE_FRAME)()
            self.library.rnnoise_process_frame(self.handle, buffer_out, buffer_in)
            return np.frombuffer(buffer_out, dtype=np.float32)

    _RNNOISE_STATE = _DllWrapper(state, lib)
    return _RNNOISE_STATE


def _apply_rnnoise(samples: np.ndarray, sample_rate: int) -> Optional[np.ndarray]:
    wrapper = _ensure_rnnoise_state()
    if wrapper is None:
        return None
    frame = _RNNOISE_FRAME
    if sample_rate != 48_000:
        scale = 48_000 / float(sample_rate)
        target = max(int(np.ceil(samples.shape[0] * scale)), frame)
        resampled = np.interp(
            np.linspace(0, samples.shape[0], target, endpoint=False),
            np.arange(samples.shape[0], dtype=float),
            samples.astype(np.float32),
        )
    else:
        resampled = samples.astype(np.float32)
    processed = []
    for start in range(0, resampled.shape[0], frame):
        chunk = resampled[start : start + frame]
        if chunk.shape[0] < frame:
            chunk = np.pad(chunk, (0, frame - chunk.shape[0]), mode="constant")
        filtered = wrapper.filter(chunk.astype(np.float32))
        processed.append(filtered[: chunk.shape[0]])
    if not processed:
        return None
    output = np.concatenate(processed)
    if sample_rate != 48_000:
        output = np.interp(
            np.linspace(0, output.shape[0], samples.shape[0], endpoint=False),
            np.arange(output.shape[0], dtype=float),
            output.astype(np.float32),
        )
    return output.astype(np.float32)


def _apply_noisereduce(samples: np.ndarray, sample_rate: int) -> Optional[np.ndarray]:
    if nr is None:
        return None
    try:
        reduced = nr.reduce_noise(y=samples.astype(np.float32), sr=sample_rate, stationary=False)
        return reduced.astype(np.float32)
    except Exception as exc:  # pragma: no cover
        LOGGER.debug("noisereduce başarısız: %s", exc)
        return None


def _apply_echo_cancellation(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    global _ECHO_PROCESSOR
    if AudioProcessing is None:
        return samples
    if _ECHO_PROCESSOR is None:
        try:
            _ECHO_PROCESSOR = AudioProcessing(
                enable_ns=True,
                enable_agc=True,
                enable_vad=False,
                enable_hpf=True,
                echo_canceller=True,
            )
        except Exception as exc:  # pragma: no cover
            LOGGER.debug("WebRTC echo canceller başlatılamadı: %s", exc)
            _ECHO_PROCESSOR = None
            return samples
    frame = int(sample_rate * 0.01)
    output = np.zeros_like(samples, dtype=np.float32)
    idx = 0
    while idx < samples.shape[0]:
        chunk = samples[idx : idx + frame]
        if chunk.shape[0] < frame:
            chunk = np.pad(chunk, (0, frame - chunk.shape[0]), mode="constant")
        processed = _ECHO_PROCESSOR.process_stream(chunk.astype(np.float32), sample_rate)
        output[idx : idx + frame] = processed[: min(frame, output.shape[0] - idx)]
        idx += frame
    return output.astype(np.float32)


def _has_voice(samples: np.ndarray, sample_rate: int) -> bool:
    if webrtcvad is None:
        _warn_basic_filtering()
        return True
    global _VAD_INSTANCE
    if _VAD_INSTANCE is None:
        try:
            _VAD_INSTANCE = webrtcvad.Vad(3)
        except Exception as exc:  # pragma: no cover
            LOGGER.debug("WebRTC VAD başlatılamadı: %s", exc)
            _warn_basic_filtering()
            return True
    vad = _VAD_INSTANCE
    frame_ms = 30
    frame_length = int(sample_rate * frame_ms / 1000)
    if frame_length % 2 != 0:
        frame_length += 1
    if frame_length <= 0:
        return False
    bytes_buffer = (samples * 32767).astype(np.int16).tobytes()
    for offset in range(0, len(bytes_buffer), frame_length * 2):
        frame = bytes_buffer[offset : offset + frame_length * 2]
        if len(frame) < frame_length * 2:
            break
        try:
            if vad.is_speech(frame, sample_rate):
                return True
        except Exception as exc:  # pragma: no cover
            LOGGER.debug("VAD değerlendirmesi başarısız: %s", exc)
            break
    return False


def process_audio(audio_data: np.ndarray, sample_rate: int) -> Optional[np.ndarray]:
    if audio_data.size == 0:
        return None
    samples = audio_data.astype(np.float32)
    cleaned = _apply_rnnoise(samples, sample_rate)
    if cleaned is None:
        cleaned = _apply_noisereduce(samples, sample_rate)
    if cleaned is None:
        _warn_basic_filtering()
        cleaned = samples.astype(np.float32)
    cleaned = _apply_echo_cancellation(cleaned, sample_rate)
    if not _has_voice(cleaned, sample_rate):
        return None
    return cleaned.astype(np.float32)
