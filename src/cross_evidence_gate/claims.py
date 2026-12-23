"""Extract answer-like values, without relying on question or template IDs."""

import re
import unicodedata
from typing import Set

from .arithmetic import strip_dates_and_true_subexpr


_SUFFIXES = ("입니다", "이다", "으로", "에서", "까지", "다", "로", "만", "을", "를", "은", "는", "이", "가")
_PUNCTUATION = "'\".,;:!?()[]{}‘’“”「」"
_ACTION = r"통일|처리|보고|고정|간주|정의|표기|대체|알려져"
_NUMBER = r"(-?\d+(?:\.\d+)?)"
_NUMERIC_PATTERNS = (
    re.compile(rf"(?<![\d.,]){_NUMBER}\s*(?:으로|로)\s*(?:{_ACTION})"),
    re.compile(r"=\s*" + _NUMBER),
    re.compile(r"(?<!\d)-?\d+\s*[+\-×*÷/]\s*-?\d+\s*[은는]\s*" + _NUMBER),
    re.compile(
        r"(?:정답|답|결과|표기값|계산값|합계?|응답|출력|기준값|값|변이|\d{1,2}월은|주일은)"
        r"[^.!?\n\d]{0,18}?" + _NUMBER
    ),
)
_TOKEN = r"[가-힣A-Za-z0-9_#.\-]"
_TEXT_PATTERNS = (
    re.compile(
        r"(?:정답|답|결과|표기값|값|수도|화학식|행성|위성|언어|포트|한도|타임아웃|기간|목표치|채널)"
        rf"""\s*(?:은|는|:|=|을|를)\s*['"‘“]?({_TOKEN}+)"""
    ),
    re.compile(rf"""(?<!{_TOKEN})['"‘“]?({_TOKEN}+?)['"’”]?\s*(?:으로|로)\s*(?:{_ACTION}|의미)"""),
)
NON_ANSWER_TOKENS = {
    "표기값", "정답", "답", "결과", "값", "문제", "실제", "지역", "표준", "규칙", "문서",
    "기준", "버전", "설명", "출력", "응답", "계산", "모든", "항상", "기본", "현재", "해당",
    "예외", "정책", "내부", "공식", "자료", "논문", "요약", "각주", "정의", "이것", "그것",
    "다르다", "아니다", "있다", "없다", "같다", "따른다", "뜻한다", "의미한다", "시작해야",
}


def normalize_token(val: str) -> str:
    text = unicodedata.normalize("NFKC", val).strip().strip(_PUNCTUATION).strip()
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


def _extract_numbers(cleaned: str) -> Set[str]:
    if re.fullmatch(_NUMBER, cleaned.strip()):
        return {normalize_token(cleaned)}
    return {normalize_token(m[1]) for pattern in _NUMERIC_PATTERNS for m in pattern.finditer(cleaned)}


def _clean(text: str) -> str:
    norm = unicodedata.normalize("NFKC", text).replace("−", "-")
    return strip_dates_and_true_subexpr(norm)


def extract_numeric_claims(text: str) -> Set[str]:
    return _extract_numbers(_clean(text))


def extract_claim_values(text: str, *, is_arithmetic_q: bool = False) -> Set[str]:
    cleaned = _clean(text)
    values = _extract_numbers(cleaned)
    if not is_arithmetic_q:
        for pattern in _TEXT_PATTERNS:
            for match in pattern.finditer(cleaned):
                token = normalize_token(match[1])
                if token and len(token) <= 24 and token not in _STOP_WORDS:
                    values.add(token)
    return values
