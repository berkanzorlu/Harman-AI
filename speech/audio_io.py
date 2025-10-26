"""
Author: Harman AI Codex Team
Purpose: Manage audio input and output routing.
TODOs:
    - Implement WASAPI loopback capture.
    - Support multiple microphone devices and latency tuning.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass
class AudioDevice:
    """Representation of an audio device."""

    name: str
    device_id: str
    is_input: bool


class AudioIO:
    """Manage audio routing between microphones and speakers."""

    def list_devices(self) -> List[AudioDevice]:
        """Return stub audio device list."""

        return [
            AudioDevice(name="Microphone", device_id="mic-001", is_input=True),
            AudioDevice(name="Speakers", device_id="spk-001", is_input=False),
        ]


__all__ = ["AudioIO", "AudioDevice"]
