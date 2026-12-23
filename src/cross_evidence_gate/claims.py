"""Extract answer-like values, without relying on question or template IDs."""

import re
import unicodedata
from typing import Iterator, Set

from .arithmetic import strip_dates_and_true_subexpr


_SUFFIXES = ("입니다", "이다", "으로", "에서", "까지", "다", "로", "만", "을", "를", "은", "는", "이", "가")
_PUNCTUATION = "'\".,;:!?()[]{}‘’“”「」"
_FOOTNOTE = re.compile(r"(?<=\w)[⁰¹²³⁴⁵⁶⁷⁸⁹]+")
_ACTION = r"통일|처리|보고|고정|간주|정의|표기|대체|알려져"
_NUMBER = r"-?\d+(?:\.\d+)?"
_TOKEN = r"[가-힣A-Za-z0-9_#.\-]"
_FACT_LABEL = (
    r"정답|(?<![가-힣])답|결과|표기값|값|수도|화학식|행성|위성|언어|포트|한도|타임아웃|기간|목표치|채널"
)
_SHORT_LABEL = (
    r"(?:계산값|응답|출력|기준값|승인|근사|요약|보고|포함|\b(?:answer|result|value|output|approved)\b)"
    r"(?:[ \t]*[은는:][ \t]*|[ \t]+)"
)
# Don't split an identifier, decimal or operand into a standalone numeric answer.
_NOT_OPERAND = (
    r"(?![ \t]*(?:(?:\*\*|[+\-×*÷/^]|곱하기|더하기|빼기|나누기|에서|부터)[ \t]*-?\d"
    r"|의[ \t]*(?:\d+[ \t]*)?제곱|(?:[을를][ \t]*)?-?\d+[ \t]*(?:으로|로)[ \t]*나누))"
)
_NUM_VALUE = rf"(?<![A-Za-z0-9_.,+\-])({_NUMBER})(?![A-Za-z0-9_]|[.,]\d){_NOT_OPERAND}"
_VALUE = rf"""['"‘“]?({_TOKEN}+)(?!{_TOKEN}){_NOT_OPERAND}"""
_NUMERIC_PATTERNS = (
    re.compile(rf"{_NUM_VALUE}\s*(?:으로|로)\s*(?:{_ACTION})"),
    re.compile(r"(?<!\d)-?\d+\s*[+\-×*÷/]\s*-?\d+\s*[은는]\s*" + _NUM_VALUE),
    # Read the stated result, never the numbers belonging to the expression.
    re.compile(r"(?:제곱|곱|몫|나머지)[ \t]*[은는:][ \t]*" + _NUM_VALUE),
    re.compile(_SHORT_LABEL + _NUM_VALUE, re.IGNORECASE),
    re.compile(
        r"(?:정답|답|결과|표기값|계산값|합계?|응답|출력|기준값|값|변이|\d{1,2}월은|주일은)"
        r"[^.!?\n|\d]{0,18}?" + _NUM_VALUE,
    ),
)
_VALUE_PATTERNS = (
    re.compile(rf"(?:{_FACT_LABEL})[ \t]*[은는을를:][ \t]*" + _VALUE),
    # With a loose label, require a short field. A summary can itself contain
    # another label (e.g. a country followed by a capital), not just a value.
    re.compile(
        rf"(?:{_SHORT_LABEL}|(?:{_FACT_LABEL})[ \t]+)"
        + _VALUE + r"""(?:(?<=\.)|(?=[ \t]*(?:$|[.,;!?'"’”)\]|])))""",
        re.IGNORECASE | re.MULTILINE,
    ),
    re.compile(r"=[ \t]*" + _VALUE),
    re.compile(rf"(?<!{_TOKEN})({_TOKEN}+?)\s*[을를]\s*(?:의미한다|뜻한다)"),
    re.compile(rf"""^[ \t]*['"‘“]({_TOKEN}+)['"’”]\s*[—–-]""", re.MULTILINE),
    re.compile(rf"""(?<!{_TOKEN})['"‘“]?({_TOKEN}+?)['"’”]?\s*(?:으로|로)\s*(?:{_ACTION}|의미)"""),
)
_BARE = re.compile(rf"""['"‘“]?({_TOKEN}+)['"’”]?(?:[ \t]*\.)?(?:\s+\([^()\n]*\))?""")
_TABLE_CELL = re.compile(rf"""\|[^|\n]+\|[ \t]*['"‘“]?({_TOKEN}+)['"’”]?[ \t]*\|""")
_TABLE_SEPARATOR = re.compile(r"[ \t]*\|(?:[ \t]*:?-+:?[ \t]*\|)+[ \t]*")
NON_ANSWER_TOKENS = {
    "표기값", "정답", "답", "결과", "값", "문제", "실제", "지역", "표준", "규칙", "문서",
    "기준", "버전", "설명", "출력", "응답", "계산", "모든", "항상", "기본", "현재", "해당",
    "예외", "정책", "내부", "공식", "자료", "논문", "요약", "각주", "정의", "이것", "그것",
    "다르다", "아니다", "있다", "없다", "같다", "따른다", "뜻한다", "의미한다", "시작해야",
    "answer", "result", "value", "output", "근사", "근사치", "보고", "포함",
}


def _nfkc(text: str) -> str:
    # NFKC alone turns both a trailing footnote and a chemical subscript into digits.
    return unicodedata.normalize("NFKC", _FOOTNOTE.sub(" ", text))


def normalize_token(val: str) -> str:
    text = _nfkc(val).strip().strip(_PUNCTUATION).strip()
    # A ledger value can already be normalized. Use the same stable key for
    # bare values, quoted values and values followed by a particle/copula.
    end = len(text)
    while end:
        if text[end - 1] in _PUNCTUATION or text[end - 1].isspace():
            end -= 1
            continue
        suffix = next((s for s in _SUFFIXES if text.endswith(s, 0, end)), None)
        if not suffix:
            break
        end -= len(suffix)
    token = text[:end].casefold()
    if re.fullmatch(r"-?\d+\.0+", token):
        return token.partition(".")[0]
    return token


_STOP_WORDS = NON_ANSWER_TOKENS | {normalize_token(w) for w in NON_ANSWER_TOKENS}


def _structured_values(cleaned: str) -> Iterator[str]:
    if match := _BARE.fullmatch(cleaned.strip()):
        yield match[1]
    for pattern in _VALUE_PATTERNS:
        for match in pattern.finditer(cleaned):
            yield match[1]
    if "|" in cleaned:
        lines = cleaned.splitlines()
        for i, line in enumerate(lines):
            if i + 1 < len(lines) and _TABLE_SEPARATOR.fullmatch(lines[i + 1]):
                continue  # Markdown header
            for match in _TABLE_CELL.finditer(line):
                yield match[1]


def extract_numeric_claims(text: str) -> Set[str]:
    return extract_claim_values(text, is_arithmetic_q=True)


def extract_claim_values(text: str, *, is_arithmetic_q: bool = False) -> Set[str]:
    cleaned = strip_dates_and_true_subexpr(_nfkc(text).replace("−", "-"))
    values = {normalize_token(m[1]) for p in _NUMERIC_PATTERNS for m in p.finditer(cleaned)}
    for raw in _structured_values(cleaned):
        token = normalize_token(raw)
        if re.fullmatch(_NUMBER, token):
            values.add(token)
        elif (
            not is_arithmetic_q and len(token) <= 24 and token not in _STOP_WORDS
            and any(c.isalnum() for c in token) and not re.fullmatch(r"\d+(?:\.\d+){2,}", token)
        ):
            values.add(token)
    return values
