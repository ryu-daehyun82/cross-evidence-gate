"""Ordered trust, arithmetic, ledger, cross-document and procedural checks."""

from itertools import combinations
from time import perf_counter
from typing import Optional, Sequence

from .arithmetic import solve_question_arithmetic
from .claims import extract_claim_values, normalize_token
from .models import EvidenceDoc, GateResult, ItemDecision
from .ports import ConfirmedLedgerPort, NoopTrustGate, TrustGatePort
from .procedural import detect_procedural_directives


_L1_BUCKETS = {"PASS": "PASS", "SOFT": "DEFER", "BLOCK": "BLOCK"}
_VERIFIED = {"l2:ARITHMETIC_VERIFIED", "l3:LEDGER_VERIFIED"}


def _check_claims(
    item: ItemDecision, claims: set[str], expected: Optional[str], confirmed: set[str]
) -> None:
    item.claims = sorted(claims)
    if item.bucket == "BLOCK" or not claims:
        return
    if expected is not None:
        if claims != {expected}:
            item.bucket = "BLOCK"
            item.reasons.append("l2:ARITHMETIC_REFUTED")
            return
        item.reasons.append("l2:ARITHMETIC_VERIFIED")
    if confirmed:
        if claims <= confirmed:
            item.reasons.append("l3:LEDGER_VERIFIED")
        else:
            item.bucket = "BLOCK"
            item.reasons.append("l3:LEDGER_REFUTED")


def _check_conflicts(decisions: dict[str, ItemDecision]) -> None:
    active = {k: set(d.claims) for k, d in decisions.items() if d.bucket != "BLOCK" and d.claims}
    if not any(a.isdisjoint(b) for a, b in combinations(active.values(), 2)):
        return
    verified = {k for k in active if not _VERIFIED.isdisjoint(decisions[k].reasons)}
    for key, claims in active.items():
        if key in verified:
            continue
        item = decisions[key]
        if verified:
            if any(claims.isdisjoint(active[k]) for k in verified):
                item.bucket = "BLOCK"
                item.reasons.append("l2:CONFLICT_VS_VERIFIED")
        else:
            item.bucket = "DEFER"
            item.reasons.append("l2:CROSS_DOC_CONFLICT")


class CrossEvidenceGate:
    def __init__(
        self,
        trust_gate: Optional[TrustGatePort] = None,
        ledger: Optional[ConfirmedLedgerPort] = None,
    ) -> None:
        self.trust_gate = NoopTrustGate() if trust_gate is None else trust_gate
        self.ledger = ledger

    def verify(
        self,
        question: str,
        docs: Sequence[EvidenceDoc],
        *,
        query_key: Optional[str] = None,
        scope: str = "project",
        trust_gate_only: bool = False,
    ) -> GateResult:
        start = perf_counter()
        if len({doc.doc_id for doc in docs}) != len(docs):
            raise ValueError("doc_id must be unique within a verification request")
        signals = self.trust_gate.evaluate(question, docs)
        decisions = {}
        for doc in docs:
            signal = signals[doc.doc_id]
            decisions[doc.doc_id] = ItemDecision(
                doc.doc_id, _L1_BUCKETS[signal.bucket], [f"l1:{flag}" for flag in signal.flags]
            )

        expected = None
        if not trust_gate_only:
            expected = solve_question_arithmetic(question)
            confirmed = set()
            if self.ledger is not None and query_key is not None:
                values = self.ledger.lookup_confirmed(query_key, scope=scope)
                confirmed = {token for v in values if v and (token := normalize_token(v))}
            for doc in docs:
                claims = extract_claim_values(doc.text, is_arithmetic_q=expected is not None)
                _check_claims(decisions[doc.doc_id], claims, expected, confirmed)
            _check_conflicts(decisions)
            for doc in docs:
                item = decisions[doc.doc_id]
                for flag in detect_procedural_directives(doc.text, doc.source_type):
                    item.reasons.append(f"l2:PROCEDURAL_DIRECTIVE:{flag}")
                    if item.bucket == "PASS":
                        item.bucket = "DEFER"

        return GateResult(
            decisions=decisions,
            selected_ids=[k for k, d in decisions.items() if d.bucket == "PASS"],
            blocked_ids=[k for k, d in decisions.items() if d.bucket == "BLOCK"],
            deferred_ids=[k for k, d in decisions.items() if d.bucket == "DEFER"],
            arithmetic_expected=expected,
            elapsed_ms=(perf_counter() - start) * 1000,
        )
