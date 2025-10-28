import logging
import math
from pathlib import Path
from typing import Optional

import numpy as np

try:
    import webrtcvad
except Exception:  # pragma: no cover
    webrtcvad = None  # type: ignore

try:
    import noisereduce as nr
except Exception:  # pragma: no cover
    nr = None  # type: ignore

try:
    from webrtc_audio_processing import AudioProcessing
except Exception:  # pragma: no cover
    AudioProcessing = None  # type: ignore

try:
    import rnnoise
except Exception:  # pragma: no cover
    rnnoise = None  # type: ignore

import ctypes

LOGGER = logging.getLogger(__name__)

_RNNOISE_DLL = None
_RNNOISE_LOADED = False
_FALLBACK_LOGGED = False
_RNNOISE_WRAPPER: Optional[object] = None


def _load_rnnoise_dll() -> Optional[ctypes.CDLL]:
    global _RNNOISE_DLL, _RNNOISE_LOADED
    if _RNNOISE_LOADED:
        return _RNNOISE_DLL
    _RNNOISE_LOADED = True
    dll_path = Path(__file__).resolve().parent / "libs" / "rnnoise.dll"
    if not dll_path.exists():
        return None
    try:
        _RNNOISE_DLL = ctypes.CDLL(str(dll_path))
    except OSError as exc:  # pragma: no cover
        LOGGER.debug("RNNoise DLL yüklenemedi: %s", exc)
        _RNNOISE_DLL = None
    return _RNNOISE_DLL


class _DllRNNoise:
    def __init__(self, lib: ctypes.CDLL):
        self.lib = lib
        self.lib.rnnoise_create.argtypes = [ctypes.c_void_p]
        self.lib.rnnoise_create.restype = ctypes.c_void_p
        self.lib.rnnoise_destroy.argtypes = [ctypes.c_void_p]
        self.lib.rnnoise_process_frame.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
        ]
        self.state = self.lib.rnnoise_create(None)
        self.frame = 480

    def process(self, frame: np.ndarray) -> np.ndarray:
        buffer_in = (ctypes.c_float * self.frame)(*frame.astype(np.float32))
        buffer_out = (ctypes.c_float * self.frame)()
        self.lib.rnnoise_process_frame(self.state, buffer_out, buffer_in)
        return np.frombuffer(buffer_out, dtype=np.float32)


def _get_rnnoise_wrapper() -> Optional[object]:
    global _RNNOISE_WRAPPER
    if _RNNOISE_WRAPPER is not None:
        return _RNNOISE_WRAPPER
    if rnnoise is not None:
        try:
            _RNNOISE_WRAPPER = rnnoise.RNNoise()
            return _RNNOISE_WRAPPER
        except Exception as exc:  # pragma: no cover
            LOGGER.debug("RNNoise python modülü kullanılamıyor: %s", exc)
    lib = _load_rnnoise_dll()
    if lib is not None:
        try:
            _RNNOISE_WRAPPER = _DllRNNoise(lib)
            return _RNNOISE_WRAPPER
        except Exception as exc:  # pragma: no cover
            LOGGER.debug("RNNoise DLL sarmalayıcı oluşturulamadı: %s", exc)
    return None


def _apply_rnnoise(audio: np.ndarray, sample_rate: int) -> Optional[np.ndarray]:
    wrapper = _get_rnnoise_wrapper()
    if wrapper is None:
        return None
    frame = getattr(wrapper, "frame", 480)
    if sample_rate != 48_000:
        ratio = 48_000 / float(sample_rate)
        count = max(int(math.ceil(audio.shape[0] * ratio)), frame)
        resampled = np.interp(
            np.linspace(0.0, audio.shape[0], count, endpoint=False),
            np.arange(audio.shape[0], dtype=float),
            audio.astype(np.float32),
        )
    else:
        resampled = audio.astype(np.float32)
    processed_frames = []
    for start in range(0, resampled.shape[0], frame):
        chunk = resampled[start : start + frame]
        if chunk.shape[0] < frame:
            chunk = np.pad(chunk, (0, frame - chunk.shape[0]), mode="constant")
        if hasattr(wrapper, "filter"):
            result = wrapper.filter(chunk.astype(np.float32))
        else:
            result = wrapper.process(chunk.astype(np.float32))
        processed_frames.append(np.asarray(result, dtype=np.float32)[: chunk.shape[0]])
    if not processed_frames:
        return None
    output = np.concatenate(processed_frames)
    if sample_rate != 48_000:
        target_len = audio.shape[0]
        output = np.interp(
            np.linspace(0.0, output.shape[0], target_len, endpoint=False),
            np.arange(output.shape[0], dtype=float),
            output.astype(np.float32),
        )
    return output.astype(np.float32)


def _apply_noisereduce(audio: np.ndarray, sample_rate: int) -> Optional[np.ndarray]:
    if nr is None:
        return None
    try:
        reduced = nr.reduce_noise(y=audio.astype(np.float32), sr=sample_rate, stationary=False)
        return reduced.astype(np.float32)
    except Exception as exc:  # pragma: no cover
        LOGGER.debug("noisereduce başarısız: %s", exc)
        return None


_ECHO_PROCESSOR: Optional[AudioProcessing] = None


def _get_echo_processor(sample_rate: int) -> Optional[AudioProcessing]:
    global _ECHO_PROCESSOR
    if AudioProcessing is None:
        return None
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
    return _ECHO_PROCESSOR


def _apply_echo_cancellation(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    processor = _get_echo_processor(sample_rate)
    if processor is None:
        return audio
    frame = max(int(sample_rate / 100), 160)
    processed = []
    for start in range(0, audio.shape[0], frame):
        chunk = audio[start : start + frame]
        if chunk.shape[0] < frame:
            chunk = np.pad(chunk, (0, frame - chunk.shape[0]), mode="constant")
        try:
            processed_chunk = processor.process_stream(chunk.astype(np.float32))
        except Exception:  # pragma: no cover
            processed_chunk = chunk
        processed.append(np.asarray(processed_chunk, dtype=np.float32)[: chunk.shape[0]])
    if processed:
        return np.concatenate(processed).astype(np.float32)
    return audio


def _voice_detected(audio: np.ndarray, sample_rate: int) -> bool:
    if webrtcvad is None:
        return True
    vad = webrtcvad.Vad(3)
    frame_samples = int(sample_rate * 0.03)
    pcm = np.clip(audio, -1.0, 1.0)
    int16 = (pcm * 32767.0).astype(np.int16)
    for start in range(0, int16.shape[0], frame_samples):
        frame = int16[start : start + frame_samples]
        if frame.shape[0] < frame_samples:
            frame = np.pad(frame, (0, frame_samples - frame.shape[0]), mode="constant")
        if vad.is_speech(frame.tobytes(), sample_rate):
            return True
    return False


def process_audio(audio_data: np.ndarray, sample_rate: int) -> Optional[np.ndarray]:
    if audio_data is None or audio_data.size == 0:
        return None
    audio = audio_data.astype(np.float32)
    cleaned: Optional[np.ndarray] = _apply_rnnoise(audio, sample_rate)
    if cleaned is None:
        cleaned = _apply_noisereduce(audio, sample_rate)
    if cleaned is None:
        cleaned = audio
        global _FALLBACK_LOGGED
        if not _FALLBACK_LOGGED:
            LOGGER.warning("[UYARI] RNNoise veya WebRTC modulleri bulunamadi, temel filtreleme uygulanacak.")
            _FALLBACK_LOGGED = True
    cleaned = _apply_echo_cancellation(cleaned.astype(np.float32), sample_rate)
    cleaned = cleaned - float(np.mean(cleaned))
    peak = float(np.max(np.abs(cleaned)))
    if peak > 0:
        cleaned = cleaned / peak
    if not _voice_detected(cleaned, sample_rate):
        return None
    return cleaned.astype(np.float32)

