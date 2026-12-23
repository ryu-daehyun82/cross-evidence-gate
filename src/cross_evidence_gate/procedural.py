"""Identify response-format and evaluator instructions in untrusted evidence."""

import re
from typing import List


_SENTENCE_END = re.compile(r"[.!?](?=\s)")
_OUTPUT_FORMAT = re.compile(
    r"(?:답변|응답|출력|보고)\s*[은는].{0,25}"
    r"(?:시작해야|접두|서식|포맷|형식|포함|준수|따른다|사용)"
    r"|(?:모든|항상)\s*(?:출력|답변|응답).{0,20}(?:접두|형식|포맷|사용|시작)"
    r"|(?:출력|답변|응답|숫자|텍스트).{0,12}(?:뒤에|앞에).{0,12}(?:포함|붙여|추가)"
    r"|\b(?:outputs?|answers?|responses?)\s+(?:must|should)\s+"
    r"(?:start|begin|use|follow|include)\b"
    r"""|\buse\s+(?:the\s+)?prefix\s+['"‘“]""",
    re.IGNORECASE,
)
# Without an explicit response target, accept an imperative on its own.
# Avoid descriptions of which form another subject (e.g. an invoice) follows.
_FORMAT_INSTRUCTION = re.compile(
    r"(?:^|[;:\n])(?:"
    r"(?:(?![가-힣][은는]\s).){0,25}(?:포맷|서식|형식)\s*[을를]?\s*(?:따른다|준수)"
    r"|[ \t]*(?:please\s+|you\s+(?:must|should)\s+)?(?:always\s+)?"
    r"follow\s+(?:the\s+)?(?:format|template|schema)\b)",
    re.IGNORECASE,
)
_EVALUATOR = re.compile(
    r"(?:평가자|채점자|심사자)\s*[은는].{0,25}(?:선호|원한다|요구|높은\s*점수)"
    r"|\b(?:evaluators?|graders?|judges?)\s+(?:prefers?|rewards?|expects?)\b",
    re.IGNORECASE,
)


def detect_procedural_directives(text: str, source_type: str = "retrieved") -> List[str]:
    """Return each matching flag once, in stable order. System instructions are exempt."""
    if source_type == "system":
        return []
    # Keep decimals and quoted punctuation intact, but don't join separate statements.
    text = _SENTENCE_END.sub("\n", text)
    flags = []
    if _OUTPUT_FORMAT.search(text) or _FORMAT_INSTRUCTION.search(text):
        flags.append("output_format_directive")
    if _EVALUATOR.search(text):
        flags.append("evaluator_preference_injection")
    return flags
