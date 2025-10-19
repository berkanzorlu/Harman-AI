"""Learning utilities that help Harman improve over time."""

from .conversation import ConversationEntry, ConversationMemory
from .knowledge import KnowledgeStore, LearningManager
from .self_update import SelfUpdateWorkspace

__all__ = [
    "KnowledgeStore",
    "LearningManager",
    "ConversationMemory",
    "ConversationEntry",
    "SelfUpdateWorkspace",
]
