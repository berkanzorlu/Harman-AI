"""Media utilities powered by :mod:`ffmpeg`.

These helpers provide thin wrappers around ``ffmpeg-python`` so automation
flows can extract audio tracks or inspect media metadata without dealing
with the underlying process management API.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import ffmpeg

__all__ = ["MediaProcessingError", "extract_audio", "probe_media"]


class MediaProcessingError(RuntimeError):
    """Raised when FFmpeg fails to process the requested media."""


def probe_media(path: str | Path) -> Dict[str, Any]:
    """Return metadata about the supplied media file.

    Parameters
    ----------
    path:
        The file to inspect.

    Returns
    -------
    dict
        Raw metadata emitted by ``ffprobe``.
    """

    try:
        return ffmpeg.probe(str(path))
    except ffmpeg.Error as exc:  # pragma: no cover - thin wrapper
        raise MediaProcessingError(f"ffprobe calistirilamadi: {exc}") from exc


def extract_audio(
    input_path: str | Path,
    output_path: str | Path,
    *,
    codec: str | None = "copy",
    overwrite: bool = True,
) -> None:
    """Extract the audio track from ``input_path`` and write it to ``output_path``.

    Parameters
    ----------
    input_path:
        Media file whose ses kanali alinacak.
    output_path:
        Hedef dosya yolu.
    codec:
        Kullanilacak ses codec'i. Varsayilan ``copy`` mevcut akisi yeniden
        kodlamadan yazar. ``None`` verilirse FFmpeg varsayilanlarini kullanir.
    overwrite:
        ``True`` ise var olan hedef dosya sessizce ezilir.
    """

    stream = ffmpeg.input(str(input_path))
    kwargs: Dict[str, Any] = {}
    if codec:
        kwargs["acodec"] = codec
    stream = ffmpeg.output(stream, str(output_path), **kwargs)

    try:
        ffmpeg.run(stream, overwrite_output=overwrite)
    except ffmpeg.Error as exc:  # pragma: no cover - thin wrapper
        raise MediaProcessingError(f"Ses akisi cikarilamadi: {exc}") from exc
