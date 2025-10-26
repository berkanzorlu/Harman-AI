"""
Author: Harman AI Codex Team
Purpose: Provide speech-to-text transcription pipeline.
TODOs:
    - Integrate Faster-Whisper inference and VAD modules.
    - Add diarization and wake-word support.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence

from speech.audio_io import AudioIO

logger = logging.getLogger(__name__)

try:  # pragma: no cover - optional heavy dependency
    from faster_whisper import WhisperModel
except Exception:  # pragma: no cover - gracefully degrade
    WhisperModel = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import speech_recognition as sr
except Exception:  # pragma: no cover - degrade gracefully
    sr = None  # type: ignore


@dataclass
class TranscriptionSegment:
    """Represents a segment of transcribed speech."""

    text: str
    start: float
    end: float


class SpeechToText:
    """Perform audio transcription with optional accelerated backends."""

    def __init__(
        self,
        model_size: str = "small",
        language: Optional[str] = None,
        compute_type: str = "int8",
    ) -> None:
        self._language = language
        self._recognizer: Optional["sr.Recognizer"] = sr.Recognizer() if sr else None
        self._whisper_model: Optional[WhisperModel] = None

        if WhisperModel is not None:  # pragma: no cover - heavy model load
            try:
                self._whisper_model = WhisperModel(model_size, device="auto", compute_type=compute_type)
            except Exception as exc:
                logger.warning("Faster-Whisper model could not be loaded: %s", exc)
                self._whisper_model = None

    def transcribe(self, audio_path: Path) -> List[TranscriptionSegment]:
        """Return transcription segments produced by the best available backend."""

        if self._whisper_model is not None:  # pragma: no cover - heavy dependency
            logger.debug("Transcribing %s using Faster-Whisper", audio_path)
            segments: List[TranscriptionSegment] = []
            for result in self._whisper_model.transcribe(str(audio_path), language=self._language)[0]:
                segments.append(
                    TranscriptionSegment(text=result.text.strip(), start=result.start or 0.0, end=result.end or 0.0)
                )
            if segments:
                return segments

        if self._recognizer is not None:
            logger.debug("Transcribing %s using SpeechRecognition", audio_path)
            try:
                with sr.AudioFile(str(audio_path)) as source:  # type: ignore[attr-defined]
                    audio = self._recognizer.record(source)
                text = self._recognizer.recognize_google(audio, language=self._language)  # type: ignore[attr-defined]
                return [TranscriptionSegment(text=text, start=0.0, end=0.0)]
            except Exception as exc:
                logger.warning("SpeechRecognition backend failed: %s", exc)

        logger.info("Falling back to stub transcription for %s", audio_path)
        return [TranscriptionSegment(text=f"(Stub) {audio_path.name}", start=0.0, end=0.0)]

    def transcribe_microphone(
        self,
        audio_io: AudioIO,
        duration: Optional[float] = None,
        temp_path: Optional[Path] = None,
    ) -> Optional[str]:
        """Capture microphone audio and return the consolidated transcription text."""

        capture_path = temp_path or Path.cwd() / "_temp_microphone_capture.wav"
        recorded_path = audio_io.record_phrase_to_file(capture_path, duration=duration)
        if recorded_path is None:
            logger.error("Microphone capture failed; no transcription generated")
            return None

        segments = self.transcribe(recorded_path)
        try:
            recorded_path.unlink(missing_ok=True)
        except Exception:  # pragma: no cover - best effort cleanup
            logger.debug("Temporary capture file could not be removed", exc_info=True)

        return self.combine_segments(segments)

    @staticmethod
    def combine_segments(segments: Sequence[TranscriptionSegment]) -> str:
        """Merge multiple transcription segments into a single string."""

        return " ".join(segment.text for segment in segments).strip()


__all__ = ["SpeechToText", "TranscriptionSegment"]
