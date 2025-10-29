"""Harman AI desktop assistant prototype."""

from .ai import LearningPlan, OpenRouterPlanner, PlannerResult, PlannerUnavailable
from .core.assistant import JarvisAssistant, AssistantResponse, UnknownCommandError
from .core.main import AssistantCore
from .core.context import AssistantContext
from .learning import ConversationMemory, KnowledgeStore, LearningManager, SelfUpdateWorkspace
from .ui import HarmanDesktopApp, launch_desktop_ui


def run_voice_assistant() -> int:
    """Entry point for the voice interface.

    Imported lazily to avoid partially initialising :mod:`assistant.voice`
    during ``python -m assistant.voice`` which previously triggered runtime
    warnings on Windows.
    """

    from .voice import run_voice_assistant as _run_voice_assistant

    return _run_voice_assistant()


__all__ = [
    "HarmanDesktopApp",
    "launch_desktop_ui",
    "JarvisAssistant",
    "AssistantCore",
    "AssistantResponse",
    "UnknownCommandError",
    "AssistantContext",
    "OpenRouterPlanner",
    "PlannerResult",
    "LearningPlan",
    "PlannerUnavailable",
    "KnowledgeStore",
    "LearningManager",
    "SelfUpdateWorkspace",
    "ConversationMemory",
    "run_voice_assistant",
]

