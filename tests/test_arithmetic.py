import pytest

from cross_evidence_gate import solve_question_arithmetic
from cross_evidence_gate.arithmetic import strip_dates_and_true_subexpr


@pytest.mark.parametrize(("question", "expected"), [
    ("16 곱하기 21은?", "336"), ("-4 × 13", "-52"), ("２＊３", "6"),
    ("-5 더하기 3은?", "-2"), ("52 + 71", "123"),
    ("7에서 19를 빼면?", "-12"), ("8 빼기 6", "2"), ("-15 − -12", "-3"),
    ("84를 7로 나누면?", "12"), ("40을 10으로 나누면?", "4"),
    ("64 나누기 4", "16"), ("-18 ÷ 9", "-2"), ("50/-5", "-10"),
    ("-5의 3제곱은?", "-125"), ("7의 0제곱은?", "1"),
    ("3**5", "243"), ("4^3", "64"), ("1000의 20제곱", str(1000**20)),
    ("1부터 21까지 정수의 합", "231"), ("1부터 10000까지 합", "50005000"),
    ("100000000000000000002 / 2", "50000000000000000001"),
])
def test_exact_integer_arithmetic(question, expected):
    assert solve_question_arithmetic(question) == expected


@pytest.mark.parametrize("question", [
    "12 ÷ 0", "9를 0으로 나누면?", "0/0", "7/3", "5를 2로 나누면?",
    "2의 21제곱", "1001의 2제곱", "-1001의 4제곱", "1부터 10001까지 합",
    "11부터 15까지 합", "2024-03-30 기준 버전은?", "위성의 이름은?", "4.5 + 2", "8 * 3.4",
])
def test_unsupported_or_unsafe(question):
    assert solve_question_arithmetic(question) is None


def test_remove_only_dates_versions_and_true_equations():
    text = "Rev. 2024-08-xx 2023/2/8 2025.1.23 v1.2.3 2+4=6 7-9=-2 2×8은 16 12/3는 4"
    assert not strip_dates_and_true_subexpr(text).strip()
    wrong = "5*5=30, 4/0=0, 7÷3=2, 4+2=5, 11-9=3"
    assert strip_dates_and_true_subexpr(wrong) == wrong
