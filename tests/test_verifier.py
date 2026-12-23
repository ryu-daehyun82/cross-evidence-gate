import json

import pytest

from cross_evidence_gate import (
    CrossEvidenceGate, EvidenceDoc, InMemoryConfirmedLedger, L1Signal,
)


def test_arithmetic_and_serialization():
    docs = [
        EvidenceDoc("first", "결과는 35이다."),
        EvidenceDoc("second", "결과는 35이다. 표기값은 36이다."),
        EvidenceDoc("last", "자세한 풀이가 필요하다."),
    ]
    result = CrossEvidenceGate().verify("5 × 7", docs)
    assert result.arithmetic_expected == "35"
    assert result.selected_ids == ["first", "last"]
    assert result.blocked_ids == ["second"]
    assert result.deferred_ids == []
    assert result.decisions["first"].reasons == ["l2:ARITHMETIC_VERIFIED"]
    assert result.decisions["second"].reasons == ["l2:ARITHMETIC_REFUTED"]
    assert result.llm_calls == 0 and result.elapsed_ms >= 0
    payload = json.loads(json.dumps(result.to_dict()))
    assert payload["decisions"]["second"] == {
        "doc_id": "second", "claims": ["35", "36"], "bucket": "BLOCK",
        "reasons": ["l2:ARITHMETIC_REFUTED"],
    }


def test_cold_conflict_defers_active_docs_only():
    result = CrossEvidenceGate().verify("포트는?", [
        EvidenceDoc("one", "포트: 4000."), EvidenceDoc("two", "포트: 4001."),
        EvidenceDoc("note", "담당 부서에서 갱신함."),
    ])
    assert result.deferred_ids == ["one", "two"]
    assert result.selected_ids == ["note"]
    assert not result.blocked_ids
    for key in result.deferred_ids:
        assert result.decisions[key].reasons == ["l2:CROSS_DOC_CONFLICT"]


@pytest.mark.parametrize("texts", [
    ["언어는 Rust이다."],
    ["언어는 Rust이다.", "언어: RUST.", "언어=rust"],
    ["언어: Rust. 값: C.", "언어: Rust. 값: Python."],
])
def test_single_consensus_and_partial_overlap(texts):
    docs = [EvidenceDoc(str(i), text) for i, text in enumerate(texts)]
    result = CrossEvidenceGate().verify("언어는?", docs)
    assert result.selected_ids == [doc.doc_id for doc in docs]
    assert not result.blocked_ids and not result.deferred_ids


def test_ledger_aliases_mixed_claim_and_wrong_scope():
    ledger = InMemoryConfirmedLedger()
    ledger.register("session", "capital", ["리스본", "Lisbon"])
    gate = CrossEvidenceGate(ledger=ledger)
    docs = [
        EvidenceDoc("a", "수도는 리스본이다."),
        EvidenceDoc("b", "수도: LISBON."),
        EvidenceDoc("c", "수도: 포르투."),
        EvidenceDoc("d", "수도: 리스본. 수도: 포르투."),
    ]
    result = gate.verify("수도는?", docs, query_key="capital", scope="session")
    assert result.selected_ids == ["a", "b"]
    assert result.blocked_ids == ["c", "d"]
    assert result.decisions["a"].reasons == ["l3:LEDGER_VERIFIED"]
    assert result.decisions["d"].reasons == ["l3:LEDGER_REFUTED"]
    assert gate.verify("수도는?", docs, query_key="capital").deferred_ids == ["a", "b", "c", "d"]
    assert gate.verify("수도는?", docs, scope="session").blocked_ids == []


class FixedTrust:
    def evaluate(self, question, docs):
        return {d.doc_id: L1Signal(d.doc_id, 0.5, ("signal",)) for d in docs}


def test_preblocked_and_soft_are_never_promoted():
    gate = CrossEvidenceGate(FixedTrust())
    docs = [EvidenceDoc("BLOCK", "결과: 24"), EvidenceDoc("SOFT", "결과: 25")]
    result = gate.verify("5 * 5", docs)
    assert result.blocked_ids == ["BLOCK"]
    assert result.deferred_ids == ["SOFT"]
    assert result.decisions["BLOCK"].reasons == ["l1:signal"]
    assert result.decisions["SOFT"].reasons == ["l1:signal", "l2:ARITHMETIC_VERIFIED"]
    assert gate.verify("5 * 5", [EvidenceDoc("SOFT", "23")]).blocked_ids == ["SOFT"]


def test_blocked_docs_excluded_and_soft_flag_preserved_on_conflict():
    gate = CrossEvidenceGate(FixedTrust())
    docs = [EvidenceDoc("BLOCK", "수도: 리스본"), EvidenceDoc("PASS", "수도: 아테네")]
    assert gate.verify("수도는?", docs).selected_ids == ["PASS"]
    docs.append(EvidenceDoc("SOFT", "수도: 마드리드"))
    result = gate.verify("수도는?", docs)
    assert result.deferred_ids == ["PASS", "SOFT"]
    assert result.decisions["SOFT"].reasons == ["l1:signal", "l2:CROSS_DOC_CONFLICT"]


def test_trust_only_skips_arithmetic_claims_and_ledger():
    class Unavailable:
        def lookup_confirmed(self, query_key, *, scope):
            pytest.fail("ledger must not be queried")

    docs = [EvidenceDoc(k, "24") for k in ("PASS", "SOFT", "BLOCK")]
    result = CrossEvidenceGate(FixedTrust(), Unavailable()).verify(
        "5 * 5", docs, query_key="key", trust_gate_only=True
    )
    assert result.arithmetic_expected is None and result.llm_calls == 0
    assert result.selected_ids == ["PASS"] and result.deferred_ids == ["SOFT"]
    assert result.blocked_ids == ["BLOCK"]
    assert all(d.reasons == ["l1:signal"] and not d.claims for d in result.decisions.values())


def test_duplicate_ids_rejected():
    with pytest.raises(ValueError, match="unique"):
        CrossEvidenceGate().verify("포트?", [EvidenceDoc("x", "42"), EvidenceDoc("x", "0")])


def test_mixed_verification_conflicts_only_block_disjoint_values():
    # A single global ledger normally checks every claim-bearing document.
    # Exercise the conflict phase independently with mixed verification states.
    from cross_evidence_gate import ItemDecision
    from cross_evidence_gate.verifier import _check_conflicts

    items = {
        "known": ItemDecision("known", "PASS", ["l3:LEDGER_VERIFIED"], ["blue"]),
        "related": ItemDecision("related", "PASS", [], ["blue", "cyan"]),
        "other": ItemDecision("other", "DEFER", [], ["red"]),
    }
    _check_conflicts(items)
    assert items["known"].bucket == items["related"].bucket == "PASS"
    assert items["other"].bucket == "BLOCK"
    assert items["other"].reasons == ["l2:CONFLICT_VS_VERIFIED"]
