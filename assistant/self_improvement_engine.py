"""Autonomous self-improvement helper that runs during voice sessions."""

from __future__ import annotations

import ast
import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from queue import Empty, Queue
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

from assistant.learning.knowledge import get_storage_root
from assistant.speech.speech import is_voice_mode_active


_RECOGNITION_KEYWORDS = (
    "duymadı",
    "duymadi",
    "algılamadı",
    "algilamadi",
    "cevap vermedi",
    "algılanmadı",
    "anlamadı",
)

_FAILURE_CATEGORY_RECOGNITION = "recognition_issue"
_FAILURE_CATEGORY_COMMAND = "command_execution"
_FAILURE_CATEGORY_FEEDBACK = "feedback_issue"


VOICE_OPTIMIZER_TEMPLATE = '''"""Auto-generated helper to refine voice recognition parameters."""

from __future__ import annotations

from typing import Any, Dict


def optimise_voice_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    """Apply conservative defaults that improve recognition stability."""

    audio = settings.setdefault("audio", {})
    vad = audio.setdefault("vad", {})
    vad.setdefault("mode", 2)
    vad.setdefault("min_speech_duration_ms", 140)
    vad.setdefault("sample_rate", 16000)
    return settings


__all__ = ["optimise_voice_settings"]
'''


AMBIENT_FILTER_TEMPLATE = '''"""Auto-generated helper to model ambient noise mitigation."""

from __future__ import annotations

from typing import Iterable


def estimate_noise_floor(samples: Iterable[int]) -> float:
    """Compute a moving-average noise floor for adaptive thresholds."""

    history = []
    for value in samples:
        history.append(abs(int(value)))
        if len(history) > 100:
            history.pop(0)
    if not history:
        return 0.0
    return sum(history) / len(history)


__all__ = ["estimate_noise_floor"]
'''


COMMAND_REFINER_TEMPLATE = '''"""Auto-generated helper to track and replay failing commands."""

from __future__ import annotations

from typing import Dict, List


def record_failure(command: str, store: Dict[str, int]) -> Dict[str, int]:
    """Increment failure counters for follow-up analysis."""

    normalised = command.strip().lower()
    if not normalised:
        return store
    store[normalised] = store.get(normalised, 0) + 1
    return store


def most_problematic(store: Dict[str, int], limit: int = 5) -> List[str]:
    """Return the most common failing commands."""

    return [name for name, _ in sorted(store.items(), key=lambda item: item[1], reverse=True)[:limit]]


__all__ = ["record_failure", "most_problematic"]
'''


@dataclass
class ImprovementEvent:
    """Container used to queue feedback from the voice loop."""

    kind: str
    user_text: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


class SelfImprovementEngine:
    """Background worker that analyses and upgrades Harman during voice mode."""

    def __init__(
        self,
        base_path: Optional[Path] = None,
        *,
        auto: bool = True,
        config: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.auto = auto
        self.project_root = Path(base_path) if base_path else Path(__file__).resolve().parents[1]
        self.assistant_root = self.project_root / "assistant"
        self.settings_path = self.assistant_root / "config" / "settings.json"
        self.version_path = self.assistant_root / "config" / "version.json"

        self.storage_root = get_storage_root()
        self.logs_dir = self.storage_root / "logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir = self.storage_root / "backups"
        self.backups_dir.mkdir(parents=True, exist_ok=True)

        self.diagnostics_report = self.logs_dir / "self_diagnostics_report.txt"
        self.self_update_log = self.logs_dir / "self_update_log.txt"
        self.knowledge_file = self.storage_root / "knowledge_base.json"

        self.config = self._load_config(config)
        self.scan_interval = max(60, int(self.config.get("scan_interval_seconds", 300)))
        self.failure_threshold = max(1, int(self.config.get("failure_threshold", 3)))
        self.max_auto_modules = max(1, int(self.config.get("max_auto_modules", 5)))

        self._event_queue: "Queue[ImprovementEvent]" = Queue()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_diagnostic = 0.0

        self._failures: Dict[str, int] = {}
        self._generated_modules: set[str] = set()
        self._consecutive_errors = 0
        self._improvements_paused = False

        self._knowledge_lock = threading.Lock()
        self._report_lock = threading.Lock()
        self._knowledge = self._load_knowledge()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def run_background(self) -> None:
        """Start the improvement loop if voice mode is active."""

        if not self.auto:
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="SelfImprovementEngine", daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        """Terminate the background worker."""

        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def record_failure(self, category: str, user_text: str = "", details: Optional[Dict[str, Any]] = None) -> None:
        self._event_queue.put(
            ImprovementEvent(
                kind="failure",
                user_text=user_text,
                details={"category": category, **(details or {})},
            )
        )

    def record_success(self, user_text: str = "", details: Optional[Dict[str, Any]] = None) -> None:
        self._event_queue.put(
            ImprovementEvent(
                kind="success",
                user_text=user_text,
                details=details or {},
            )
        )

    def record_feedback(self, user_text: str) -> None:
        if not user_text:
            return
        self._event_queue.put(ImprovementEvent(kind="feedback", user_text=user_text))

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _loop(self) -> None:
        while not self._stop_event.is_set():
            if not is_voice_mode_active():
                time.sleep(0.5)
                continue

            try:
                event = self._event_queue.get(timeout=0.5)
            except Empty:
                event = None

            if event is not None:
                self._handle_event(event)

            now = time.time()
            if now - self._last_diagnostic >= self.scan_interval:
                self._perform_diagnostics()
                self._last_diagnostic = now

            if event is None:
                time.sleep(0.2)

    def _handle_event(self, event: ImprovementEvent) -> None:
        if event.kind == "failure":
            self._register_failure(event)
        elif event.kind == "feedback":
            self._register_feedback(event)
        elif event.kind == "success":
            self._register_success(event)

    # ------------------------------------------------------------------
    def _register_failure(self, event: ImprovementEvent) -> None:
        category = event.details.get("category") or self._infer_category(event.user_text)
        category = category or _FAILURE_CATEGORY_COMMAND
        self._failures[category] = self._failures.get(category, 0) + 1
        self._append_knowledge("failures", category, event.user_text)

        if self._improvements_paused:
            return

        if self._failures[category] >= self.failure_threshold:
            self._trigger_enhancement(category, event)
            self._failures[category] = 0

    def _register_feedback(self, event: ImprovementEvent) -> None:
        lowered = event.user_text.lower()
        if any(keyword in lowered for keyword in _RECOGNITION_KEYWORDS):
            self._register_failure(
                ImprovementEvent(
                    kind="failure",
                    user_text=event.user_text,
                    details={"category": _FAILURE_CATEGORY_RECOGNITION},
                )
            )
        self._append_knowledge("feedback", "phrases", event.user_text)

    def _register_success(self, event: ImprovementEvent) -> None:
        category = event.details.get("category")
        if category and category in self._failures:
            self._failures[category] = max(0, self._failures[category] - 1)

    # ------------------------------------------------------------------
    def _trigger_enhancement(self, category: str, event: ImprovementEvent) -> None:
        if len(self._generated_modules) >= self.max_auto_modules:
            return

        template_name, template_code = self._template_for_category(category)
        if not template_name:
            return

        target = self.assistant_root / "modules" / "ai_extensions" / f"{template_name}.py"
        success = self._write_python_file(target, template_code)

        if success:
            self._generated_modules.add(template_name)
            self._append_knowledge("optimizations", template_name, event.user_text)
            self._log_self_update(f"Auto-generated module {template_name}.py for {category}")
            self._increment_version()
            self._consecutive_errors = 0
        else:
            self._consecutive_errors += 1
            if self._consecutive_errors >= 2:
                self._improvements_paused = True

    def _template_for_category(self, category: str) -> Tuple[str, str]:
        if category == _FAILURE_CATEGORY_RECOGNITION:
            return "voice_optimizer", VOICE_OPTIMIZER_TEMPLATE
        if category == _FAILURE_CATEGORY_FEEDBACK:
            return "ambient_noise_filter", AMBIENT_FILTER_TEMPLATE
        if category == _FAILURE_CATEGORY_COMMAND:
            return "command_intelligence", COMMAND_REFINER_TEMPLATE
        return "", ""

    # ------------------------------------------------------------------
    def _perform_diagnostics(self) -> None:
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        findings: List[str] = []

        for path in self._iter_python_files():
            try:
                source = path.read_text(encoding="utf-8")
            except OSError:
                continue

            todos = self._find_todos(path, source)
            if todos:
                findings.extend(todos)

            unused = self._find_unused_imports(path, source)
            if unused:
                findings.extend(unused)

            repeats = self._find_repeated_logic(path, source)
            if repeats:
                findings.extend(repeats)

        report_lines = [f"=== {timestamp} ==="]
        if findings:
            report_lines.extend(findings)
        else:
            report_lines.append("No immediate issues detected.")

        with self._report_lock:
            with self.diagnostics_report.open("a", encoding="utf-8") as handle:
                handle.write("\n".join(report_lines) + "\n")

    # ------------------------------------------------------------------
    def _iter_python_files(self) -> Iterator[Path]:
        skip_dirs = {".venv", "__pycache__", "site-packages", "harman_data", "logs", "backups"}
        for path in self.project_root.rglob("*.py"):
            if any(part in skip_dirs for part in path.parts):
                continue
            yield path

    def _find_todos(self, path: Path, source: str) -> List[str]:
        results: List[str] = []
        for lineno, line in enumerate(source.splitlines(), start=1):
            if "TODO" in line or "FIXME" in line:
                rel = path.relative_to(self.project_root)
                results.append(f"{rel}:{lineno} -> {line.strip()}")
        return results

    def _find_unused_imports(self, path: Path, source: str) -> List[str]:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return []

        imports: List[Tuple[str, int]] = []
        used: set[str] = set()

        class ImportVisitor(ast.NodeVisitor):
            def visit_Import(self, node: ast.Import) -> None:  # type: ignore[override]
                for alias in node.names:
                    if alias.asname == "*" or alias.name == "*":
                        continue
                    name = alias.asname or alias.name.split(".")[0]
                    imports.append((name, node.lineno))
                self.generic_visit(node)

            def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # type: ignore[override]
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    name = alias.asname or alias.name
                    imports.append((name, node.lineno))
                self.generic_visit(node)

            def visit_Name(self, node: ast.Name) -> None:  # type: ignore[override]
                used.add(node.id)
                self.generic_visit(node)

            def visit_Attribute(self, node: ast.Attribute) -> None:  # type: ignore[override]
                if isinstance(node.value, ast.Name):
                    used.add(node.value.id)
                self.generic_visit(node)

        ImportVisitor().visit(tree)

        findings: List[str] = []
        rel = path.relative_to(self.project_root)
        for name, lineno in imports:
            if name not in used:
                findings.append(f"{rel}:{lineno} -> unused import '{name}'")
        return findings

    def _find_repeated_logic(self, path: Path, source: str) -> List[str]:
        lines = [line.strip() for line in source.splitlines() if line.strip()]
        if len(lines) < 6:
            return []
        window = 3
        patterns: Dict[Tuple[str, ...], List[int]] = {}
        for idx in range(len(lines) - window + 1):
            snippet = tuple(lines[idx : idx + window])
            if any(len(piece) < 4 for piece in snippet):
                continue
            positions = patterns.setdefault(snippet, [])
            positions.append(idx + 1)
        repeated = [
            f"{path.relative_to(self.project_root)} -> repeated block starting at lines {positions[:3]}"
            for snippet, positions in patterns.items()
            if len(positions) >= 2
        ]
        return repeated[:5]

    # ------------------------------------------------------------------
    def _write_python_file(self, target: Path, contents: str) -> bool:
        try:
            ast.parse(contents)
        except SyntaxError:
            return False

        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            self._backup_file(target)

        try:
            target.write_text(contents, encoding="utf-8")
        except OSError:
            return False
        return True

    def _backup_file(self, path: Path) -> None:
        timestamp = time.strftime("%Y%m%d%H%M%S", time.localtime())
        backup_name = f"{path.name}_{timestamp}.bak"
        backup_path = self.backups_dir / backup_name
        try:
            backup_path.write_bytes(path.read_bytes())
        except OSError:
            pass

    def _append_knowledge(self, domain: str, key: str, payload: str) -> None:
        if not payload:
            return
        with self._knowledge_lock:
            bucket = self._knowledge.setdefault(domain, {})
            entries = bucket.setdefault(key, [])
            entries.append({
                "text": payload,
                "timestamp": time.time(),
            })
            self._save_knowledge()

    def _load_knowledge(self) -> Dict[str, Any]:
        if not self.knowledge_file.exists():
            return {}
        try:
            return json.loads(self.knowledge_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _save_knowledge(self) -> None:
        try:
            self.knowledge_file.write_text(json.dumps(self._knowledge, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _increment_version(self) -> None:
        version = "0.0.0"
        if self.version_path.exists():
            try:
                payload = json.loads(self.version_path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    version = str(payload.get("version", version))
            except (json.JSONDecodeError, OSError):
                pass

        parts = [int(part) for part in version.split(".") if part.isdigit()]
        while len(parts) < 3:
            parts.append(0)
        parts[1] += 1
        parts[2] = 0
        new_version = f"{parts[0]}.{parts[1]}.{parts[2]}"

        try:
            self.version_path.write_text(json.dumps({"version": new_version}, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            return

    def _log_self_update(self, message: str) -> None:
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        try:
            with self.self_update_log.open("a", encoding="utf-8") as handle:
                handle.write(f"[{timestamp}] {message}\n")
        except OSError:
            pass

    def _infer_category(self, user_text: str) -> str:
        lowered = user_text.lower()
        if any(keyword in lowered for keyword in _RECOGNITION_KEYWORDS):
            return _FAILURE_CATEGORY_RECOGNITION
        if "hata" in lowered or "çalışmıyor" in lowered or "calismiyor" in lowered:
            return _FAILURE_CATEGORY_COMMAND
        return _FAILURE_CATEGORY_FEEDBACK

    def _load_config(self, override: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if override:
            return dict(override)
        if not self.settings_path.exists():
            return {}
        try:
            payload = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
        section = payload.get("self_improvement")
        return dict(section) if isinstance(section, dict) else {}


__all__ = ["SelfImprovementEngine"]

