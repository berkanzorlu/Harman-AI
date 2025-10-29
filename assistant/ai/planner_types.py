"""Shared planner data structures used by Harman AI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


class PlannerUnavailable(RuntimeError):
    """Raised when a planner backend cannot be used."""


@dataclass
class PlannerResult:
    """Structured output returned by a planner invocation."""

    say: str
    command: Optional[str] = None


@dataclass
class LearningPlan:
    """Represents a set of commands suggested for a new task."""

    say: str
    commands: List[str]
    notes: str = ""


__all__ = ["PlannerUnavailable", "PlannerResult", "LearningPlan"]
