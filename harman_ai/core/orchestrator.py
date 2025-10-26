"""Central orchestration entry point for Harman AI Supreme."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional

from assistant.core.assistant import JarvisAssistant
from assistant.voice import run_voice_assistant
from assistant.logging_utils import configure_logging

LOGGER = logging.getLogger(__name__)


@dataclass
class HarmanOrchestrator:
    """Coordinates voice, automation, and learning subsystems."""

    enable_voice: bool = True
    enable_learning: bool = True
    debug: bool = False

    def __post_init__(self) -> None:
        configure_logging(debug=self.debug)
        LOGGER.debug("HarmanOrchestrator initialised with voice=%s, learning=%s", self.enable_voice, self.enable_learning)
        self._assistant: Optional[JarvisAssistant] = None

    async def start(self) -> None:
        """Boot the orchestrator and background services."""
        LOGGER.info("Starting Harman AI Supreme orchestrator")
        self._assistant = JarvisAssistant()
        if self.enable_voice:
            await self._launch_voice()

    async def _launch_voice(self) -> None:
        LOGGER.info("Launching voice assistant loop")
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, run_voice_assistant)

    async def shutdown(self) -> None:
        LOGGER.info("Shutting down Harman AI Supreme orchestrator")
        if self._assistant:
            await asyncio.to_thread(self._assistant.shutdown)
            self._assistant = None


async def main() -> None:
    orchestrator = HarmanOrchestrator()
    try:
        await orchestrator.start()
    finally:
        await orchestrator.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
