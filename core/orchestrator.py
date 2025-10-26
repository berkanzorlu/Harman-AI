"""
Author: Harman AI Codex Team
Purpose: Central orchestrator coordinating user intents across modules.
TODOs:
    - Implement robust concurrency and scheduling policies.
    - Expand telemetry hooks for monitoring and analytics.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.task_planner import TaskPlanner
from core.llm_interface import LLMInterface
from memory.rag_interface import RetrievalAugmentedGenerator


@dataclass
class OrchestrationContext:
    """Shared context accessible by modules during orchestration."""

    conversation_history: List[Dict[str, Any]] = field(default_factory=list)
    memory_cache: Dict[str, Any] = field(default_factory=dict)
    permissions_level: int = 0


class Orchestrator:
    """Routes user commands to the appropriate subsystem."""

    def __init__(self, planner: TaskPlanner, llm: LLMInterface, rag: RetrievalAugmentedGenerator) -> None:
        self._planner = planner
        self._llm = llm
        self._rag = rag
        self._context = OrchestrationContext()

    @property
    def context(self) -> OrchestrationContext:
        """Return the mutable orchestration context."""

        return self._context

    def handle_user_input(self, user_input: str) -> Dict[str, Any]:
        """Process user input and return an aggregated response payload."""

        plan = self._planner.generate_plan(user_input, self._context)
        retrieval_bundle = self._rag.retrieve_context(user_input)
        response = self._llm.generate_response(
            prompt=user_input,
            plan=plan,
            memory_context=retrieval_bundle,
            conversation_history=self._context.conversation_history,
        )
        self._context.conversation_history.append({"user": user_input, "assistant": response["message"]})
        return {"plan": plan, "response": response, "retrieval": retrieval_bundle}

    def update_permission_level(self, level: int) -> None:
        """Update the current permission level for downstream modules."""

        self._context.permissions_level = level


__all__ = ["Orchestrator", "OrchestrationContext"]
