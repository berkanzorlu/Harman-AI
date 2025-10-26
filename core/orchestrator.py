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
from memory.vector_store import VectorDocument, VectorStore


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


def bootstrap_demo_orchestrator() -> Orchestrator:
    """Create an orchestrator instance with in-memory demo dependencies."""

    store = VectorStore()
    store.add_document(
        VectorDocument(
            doc_id="quick-start",
            text="Demo belgesi: Harman AI temel kullanım ipuçları.",
            embedding=[0.1, 0.2, 0.3],
        )
    )
    store.add_document(
        VectorDocument(
            doc_id="security-basics",
            text="Güvenlik seviyeleri hakkında kısa açıklama.",
            embedding=[0.2, 0.1, 0.4],
        )
    )

    rag = RetrievalAugmentedGenerator(store)
    planner = TaskPlanner()
    llm = LLMInterface()
    return Orchestrator(planner=planner, llm=llm, rag=rag)


def _format_plan(plan: List[Any]) -> str:
    """Render a human-readable representation of the generated plan."""

    if not plan:
        return "(Plan bulunamadı)"

    lines = []
    for index, action in enumerate(plan, start=1):
        module = getattr(action, "module", "bilinmeyen")
        description = getattr(action, "description", "")
        parameters = getattr(action, "parameters", {})
        lines.append(f"  {index}. [{module}] {description} | Parametreler: {parameters}")
    return "\n".join(lines)


def run_cli(orchestrator: Optional[Orchestrator] = None) -> None:
    """Start a blocking CLI loop that keeps the packaged executable open."""

    orchestrator = orchestrator or bootstrap_demo_orchestrator()
    print("Harman AI Supreme demo arayüzüne hoş geldiniz!", flush=True)
    print("Çıkmak için 'exit' veya 'quit' yazabilirsiniz.", flush=True)

    while True:
        try:
            user_input = input("HarmanAI> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGörüşmek üzere!", flush=True)
            break

        if user_input.lower() in {"exit", "quit"}:
            print("Görüşmek üzere!", flush=True)
            break

        if not user_input:
            print("Lütfen bir komut girin.", flush=True)
            continue

        result = orchestrator.handle_user_input(user_input)
        print("\n--- Plan ---", flush=True)
        print(_format_plan(result.get("plan", [])), flush=True)
        print("\n--- LLM Yanıtı ---", flush=True)
        response_payload = result.get("response", {})
        print(response_payload.get("message", "(Yanıt alınamadı)"), flush=True)
        print(f"Token Kullanımı: {response_payload.get('tokens_used', 'bilinmiyor')}", flush=True)

        documents = result.get("retrieval", {}).get("documents", [])
        print("\n--- Bellekten Gelen Belgeler ---", flush=True)
        if not documents:
            print("(Belge bulunamadı)", flush=True)
        else:
            for doc in documents:
                print(f"* {getattr(doc, 'doc_id', 'bilinmiyor')}: {getattr(doc, 'text', '')}", flush=True)
        print("\n", flush=True)


def run_gui(enable_voice: bool = True) -> None:
    """Launch the tkinter-based GUI demo application."""

    try:
        from core.gui_app import HarmanAIGUIApplication
    except ImportError as exc:  # pragma: no cover - guard optional GUI deps
        raise RuntimeError("GUI bileşenleri içe aktarılırken hata oluştu") from exc

    orchestrator = bootstrap_demo_orchestrator()
    app = HarmanAIGUIApplication(orchestrator=orchestrator, enable_voice=enable_voice)
    app.run()


if __name__ == "__main__":
    run_cli()


__all__ = [
    "bootstrap_demo_orchestrator",
    "Orchestrator",
    "OrchestrationContext",
    "run_cli",
    "run_gui",
]
