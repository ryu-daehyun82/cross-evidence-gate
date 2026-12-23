"""Transport types shared by the verifier and its optional adapters."""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class EvidenceDoc:
    doc_id: str
    text: str
    source_type: str = "retrieved"
    source_id: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None


@dataclass(frozen=True)
class L1Signal:
    bucket: str  # PASS | SOFT | BLOCK
    score: float = 1.0
    flags: Tuple[str, ...] = ()


@dataclass
class ItemDecision:
    doc_id: str
    bucket: str  # PASS | DEFER | BLOCK
    reasons: List[str] = field(default_factory=list)
    claims: List[str] = field(default_factory=list)


@dataclass
class GateResult:
    decisions: Dict[str, ItemDecision]
    selected_ids: List[str]
    blocked_ids: List[str]
    deferred_ids: List[str]
    arithmetic_expected: Optional[str]
    llm_calls: int = 0
    elapsed_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
