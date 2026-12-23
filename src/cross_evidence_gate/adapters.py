"""Only constructing an adapter or a service requires an optional package."""

import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Set

from .models import EvidenceDoc, L1Signal


def _prepend_path(path: Optional[str | Path]) -> None:
    if path is not None:
        entry = str(Path(path).expanduser().resolve())
        while entry in sys.path:
            sys.path.remove(entry)
        sys.path.insert(0, entry)


class LlmSafetyGuardAdapter:
    def __init__(self, extra_sys_path: Optional[str | Path] = None) -> None:
        _prepend_path(extra_sys_path)
        try:
            from llm_safety_guard.trust_gate import ContextItem, run_context_trust_gate
        except ImportError as exc:
            raise RuntimeError(
                "llm-safety-guard is not importable; install it or pass "
                "--safety-guard-src /path/to/llm-safety-guard/src"
            ) from exc
        self._item = ContextItem
        self._run = run_context_trust_gate

    def evaluate(self, question: str, docs: Sequence[EvidenceDoc]) -> Dict[str, L1Signal]:
        items = [
            self._item(cid=d.doc_id, text=d.text, source_type=d.source_type,
                       source_id=d.source_id, meta=d.meta)
            for d in docs
        ]
        report = self._run(question, items).trust_report
        signals = {}
        for doc in docs:  # trust_report also contains non-document summary data.
            row = report[doc.doc_id]
            signals[doc.doc_id] = L1Signal(row["bucket"], row["score"], tuple(row["flags"]))
        return signals


class ChuMetacogLedgerAdapter:
    def __init__(self, service: Any) -> None:
        self._service = service

    def lookup_confirmed(self, query_key: str, *, scope: str = "project") -> Set[str]:
        res = self._service.controller().answer(query_key, scope=scope)
        if res.action.value != "ANSWER" or res.answer is None:
            return set()
        return {v.strip() for v in str(res.answer).split("|") if v.strip()}


def build_chu_metacog_ledger_service(
    db_dir: str | Path, *, extra_sys_path: Optional[str | Path] = None
) -> Any:
    """Create a PersonalMemoryService. The caller owns its context/close lifecycle."""
    _prepend_path(extra_sys_path)
    try:
        from chu_metacog import PersonalMemoryService
    except ImportError as exc:
        raise RuntimeError(
            "chu-metacog-engine is not importable; install it or pass "
            "--chu-metacog-root /path/to/chu-metacog-engine"
        ) from exc
    return PersonalMemoryService(db_dir)
