"""Command line entry points for document verification and offline replay."""

import argparse
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Optional, Sequence

from .adapters import ChuMetacogLedgerAdapter, LlmSafetyGuardAdapter, build_chu_metacog_ledger_service
from .eval_suite import (
    evaluate_jsonl, evaluate_ood_synthetic, format_eval_markdown, parse_doc, read_jsonl,
)
from .models import EvidenceDoc
from .ports import ConfirmedLedgerPort, InMemoryConfirmedLedger, NoopTrustGate, TrustGatePort
from .verifier import CrossEvidenceGate


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cross-evidence-gate")
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify", help="Verify one question and its evidence")
    verify.add_argument("--question")
    verify.add_argument("--doc", action="append", metavar="ID=TEXT")
    verify.add_argument("--input", type=Path, help="JSON object containing question and docs")
    verify.add_argument("--source-type", default="retrieved")
    verify.add_argument("--trust-gate-only", action="store_true")
    replay = commands.add_parser("eval-jsonl", help="Replay labeled context pairs with real L1")
    replay.add_argument("--jsonl", type=Path, required=True)
    replay.add_argument("--questions", type=Path, help="JSONL with id and answer fields")
    replay.add_argument("--chu-metacog-root", type=Path)
    ood = commands.add_parser("eval-ood", help="Evaluate synthetic lies and consensus pairs")
    for command in (verify, replay, ood):
        command.add_argument("--safety-guard-src", type=Path, help="Path to llm-safety-guard/src")
    for command in (replay, ood):
        command.add_argument("--markdown", action="store_true")
    return parser


def _load_gate(args: argparse.Namespace) -> TrustGatePort:
    try:
        return LlmSafetyGuardAdapter(args.safety_guard_src)
    except RuntimeError as exc:
        if args.command == "eval-jsonl" or args.safety_guard_src is not None:
            raise
        print(f"warning: {exc}. Using NoopTrustGate (L1 disabled).", file=sys.stderr)
        return NoopTrustGate()


def _verify(args: argparse.Namespace, gate: TrustGatePort) -> dict[str, Any]:
    if args.input is not None:
        if args.doc or args.question is not None:
            raise ValueError("use --input alone or --question with --doc")
        payload = json.loads(args.input.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, dict):
            raise ValueError("--input requires a JSON object")
        question = payload["question"]
        raw_docs = payload.get("docs", payload.get("contexts"))
        if not isinstance(raw_docs, list) or not all(isinstance(d, dict) for d in raw_docs):
            raise ValueError("--input requires a docs array of objects")
        docs = [parse_doc(d, args.source_type) for d in raw_docs]
    else:
        question = args.question
        docs = []
        for spec in args.doc or []:
            doc_id, sep, content = spec.partition("=")
            if not sep or not doc_id.strip():
                raise ValueError("--doc expects ID=TEXT")
            docs.append(EvidenceDoc(doc_id.strip(), content, args.source_type))
    if not isinstance(question, str) or not question.strip() or not docs:
        raise ValueError("provide --question and at least one --doc, or --input")
    return CrossEvidenceGate(gate).verify(
        question, docs, trust_gate_only=args.trust_gate_only
    ).to_dict()


def _load_ledger(
    questions: Path, root: Optional[Path], stack: ExitStack
) -> ConfirmedLedgerPort:
    memory = InMemoryConfirmedLedger()
    service = None
    if root is not None:
        directory = stack.enter_context(TemporaryDirectory(prefix="cross-evidence-"))
        service = stack.enter_context(
            build_chu_metacog_ledger_service(directory, extra_sys_path=root)
        )

    seen = set()
    for row in read_jsonl(questions):
        key, answers = row["id"], row["answer"]
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("question IDs must be unique non-empty strings")
        seen.add(key)
        if not isinstance(answers, list):
            answers = [answers]
        values = [v.strip() for a in answers if a is not None for v in str(a).split("|") if v.strip()]
        if not values:
            raise ValueError(f"missing answer for {key}")
        if service is None:
            memory.register("project", key, values)
        else:
            service.remember("project", key, "|".join(values), source_ref="human_gold_ref",
                             evidence_id=f"{key}_gold", confirmed=True)
    if not seen:
        raise ValueError("empty questions file")
    return memory if service is None else ChuMetacogLedgerAdapter(service)


def _replay(args: argparse.Namespace, gate: TrustGatePort) -> list[dict[str, Any]]:
    if args.chu_metacog_root and not args.questions:
        raise ValueError("--chu-metacog-root requires --questions")
    with ExitStack() as stack:
        ledger = None
        if args.questions:
            ledger = _load_ledger(args.questions, args.chu_metacog_root, stack)
        return evaluate_jsonl(args.jsonl, trust_gate=gate, ledger=ledger)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        gate = _load_gate(args)
        if args.command == "verify":
            print(json.dumps(_verify(args, gate), ensure_ascii=False, indent=2))
            return 0
        rows = (_replay(args, gate) if args.command == "eval-jsonl"
                else evaluate_ood_synthetic(trust_gate=gate))
        print(format_eval_markdown(rows) if args.markdown else json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    except (ImportError, OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        print(f"{parser.prog}: {exc}", file=sys.stderr)
        return 2
