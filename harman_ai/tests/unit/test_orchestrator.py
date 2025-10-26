"""Smoke tests for HarmanOrchestrator."""
from harman_ai.core.orchestrator import HarmanOrchestrator


def test_orchestrator_init() -> None:
    orchestrator = HarmanOrchestrator(enable_voice=False)
    assert orchestrator.enable_voice is False
