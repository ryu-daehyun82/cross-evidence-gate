"""Structural interfaces and local implementations requiring no external services."""

from typing import Dict, Iterable, Protocol, Sequence, Set

from .claims import normalize_token
from .models import EvidenceDoc, L1Signal


class TrustGatePort(Protocol):
    def evaluate(self, question: str, docs: Sequence[EvidenceDoc]) -> Dict[str, L1Signal]:
        ...


class ConfirmedLedgerPort(Protocol):
    def lookup_confirmed(self, query_key: str, *, scope: str = "project") -> Set[str]:
        ...


class NoopTrustGate:
    def evaluate(self, question: str, docs: Sequence[EvidenceDoc]) -> Dict[str, L1Signal]:
        return {doc.doc_id: L1Signal("PASS") for doc in docs}


class InMemoryConfirmedLedger:
    def __init__(self) -> None:
        self._values: dict[tuple[str, str], set[str]] = {}

    def register(self, scope: str, key: str, values: Iterable[str]) -> None:
        """Replace the accepted spellings for one scoped key."""
        if isinstance(values, str):
            values = [values]
        self._values[scope, key] = {t for v in values if (t := normalize_token(v))}

    def lookup_confirmed(self, query_key: str, *, scope: str = "project") -> Set[str]:
        return self._values.get((scope, query_key), set()).copy()
