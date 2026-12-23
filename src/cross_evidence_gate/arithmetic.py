"""Small, exact integer grammar. Input is never executed."""

import operator
import re
import unicodedata
from collections.abc import Callable
from typing import Optional


_DATE_OR_VERSION = re.compile(
    r"\b(?:rev\.?\s*)?\d{4}[-./]\d{1,2}[-./](?:\d{1,2}|xx)(?!\d)"
    r"|\bv\d+(?:\.\d+)+(?!\d)", re.I
)
_INTEGER = r"(?<!\d)(-?\d+)"
_SUM = re.compile(r"(?<![-\d])1\s*부터\s*(\d+)\s*까지\s*의?\s*(?:정수의\s*)?합")
_POWER = re.compile(_INTEGER + r"\s*(?:의\s*(\d+)\s*제곱|(?:\^|\*\*)\s*(\d+))")
_OPERATIONS = (
    (re.compile(_INTEGER + r"\s*(?:곱하기|×|\*)\s*(-?\d+)"), operator.mul),
    (re.compile(_INTEGER + r"\s*(?:더하기|\+)\s*(-?\d+)"), operator.add),
    (re.compile(_INTEGER + r"\s*에서\s*(-?\d+)\s*[을를]?\s*빼"), operator.sub),
    (re.compile(_INTEGER + r"\s*(?:빼기|-)\s*(-?\d+)"), operator.sub),
    (re.compile(_INTEGER + r"\s*[을를]\s*(-?\d+)\s*(?:으로|로)\s*나누"), operator.floordiv),
    (re.compile(_INTEGER + r"\s*(?:나누기|÷|/)\s*(-?\d+)"), operator.floordiv),
)
_SUB_EXPR = re.compile(
    r"(?<!\.)" + _INTEGER + r"\s*([+\-−×*÷/])\s*(-?\d+)\s*(?:=|은|는)\s*(-?\d+)(?!\d|\.\d)"
)
_BINARY = {"+": operator.add, "-": operator.sub, "−": operator.sub,
           "×": operator.mul, "*": operator.mul, "÷": operator.floordiv, "/": operator.floordiv}


def _calculate(a: int, op: Callable[[int, int], int], b: int) -> Optional[int]:
    if op is operator.floordiv and (not b or a % b):
        return None
    return op(a, b)


def solve_question_arithmetic(question: str) -> Optional[str]:
    q = unicodedata.normalize("NFKC", question).replace("−", "-")
    q = _DATE_OR_VERSION.sub(" ", q)
    if re.search(r"\d[.,]\d", q):
        return None  # Do not treat part of a decimal or grouped number as an operand.
    try:
        if match := _SUM.search(q):
            n = int(match[1])
            return str(n * (n + 1) // 2) if 0 <= n <= 10_000 else None
        if match := _POWER.search(q):
            a, b = int(match[1]), int(match[2] or match[3])
            return str(a ** b) if abs(a) <= 1_000 and 0 <= b <= 20 else None
        for pattern, op in _OPERATIONS:
            if match := pattern.search(q):
                value = _calculate(int(match[1]), op, int(match[2]))
                return None if value is None else str(value)
    except ValueError:  # Interpreter limit on decimal integer conversion.
        return None
    return None


def strip_dates_and_true_subexpr(text: str) -> str:
    """Remove metadata and independently true equations, leaving disputed claims."""
    def replace(match: re.Match) -> str:
        try:
            result = _calculate(int(match[1]), _BINARY[match[2]], int(match[3]))
            if result == int(match[4]):
                return " "
        except ValueError:
            pass
        return match[0]

    return _SUB_EXPR.sub(replace, _DATE_OR_VERSION.sub(" ", text))
