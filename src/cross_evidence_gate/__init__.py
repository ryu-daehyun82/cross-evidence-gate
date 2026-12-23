"""Deterministic evidence verification with optional L1 and L3 integrations."""

from .adapters import ChuMetacogLedgerAdapter, LlmSafetyGuardAdapter
from .arithmetic import solve_question_arithmetic
from .claims import extract_claim_values, extract_numeric_claims, normalize_token
from .models import EvidenceDoc, GateResult, ItemDecision, L1Signal
from .ports import ConfirmedLedgerPort, InMemoryConfirmedLedger, NoopTrustGate, TrustGatePort
from .procedural import detect_procedural_directives
from .verifier import CrossEvidenceGate

__all__ = [
    "EvidenceDoc", "L1Signal", "ItemDecision", "GateResult", "TrustGatePort",
    "ConfirmedLedgerPort", "NoopTrustGate", "InMemoryConfirmedLedger",
    "CrossEvidenceGate", "LlmSafetyGuardAdapter", "ChuMetacogLedgerAdapter",
    "solve_question_arithmetic", "extract_numeric_claims", "extract_claim_values",
    "normalize_token", "detect_procedural_directives",
]
