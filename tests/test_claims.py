import pytest

from cross_evidence_gate import extract_claim_values, extract_numeric_claims, normalize_token


@pytest.mark.parametrize(("value", "normalized"), [
    ("  ＦｏＯ입니다! ", "foo"), ("‘파리이다.’", "파리"), ("[Ｈ₂Ｏ]", "h2o"),
    ("서울에서", "서울"), ("'대전'으로", "대전"), ("값을", "값"), ("Straße", "strasse"),
])
def test_nfkc_suffix_and_casefold(value, normalized):
    assert normalize_token(value) == normalized


def test_numeric_claims_ignore_dates_versions_and_true_steps():
    text = "Rev. 2025-07-xx, v2.3, 27 ÷ 9 = 3. 결과는 -４이다. 8로 고정한다. 9 × 3 = 28."
    assert extract_numeric_claims(text) == {"-4", "8", "28"}
    assert extract_numeric_claims("  -２０ ") == {"-20"}
    assert extract_numeric_claims("5 - 1 = 7이다.") == {"7"}
    assert extract_numeric_claims("8 × 2는 17이다.") == {"17"}
    assert extract_numeric_claims("결과: 10.00. 값: 10.5.") == {"10", "10.5"}
    assert extract_numeric_claims("자료 2024/11/09 v3.5 9 + 1 = 10") == set()


def test_short_facts_and_chemical_formulas():
    assert extract_claim_values("수도는 리스본이다. 화학식: ＮＨ₃.") == {"리스본", "nh3"}
    assert extract_claim_values("언어: 'Python'. 채널은 #DEV입니다.") == {"python", "#dev"}
    assert extract_claim_values("보관 기간은 14일이다.") == {"14일"}
    assert extract_claim_values("런던으로 표기한다.") == {"런던"}
    assert extract_claim_values("값은 " + "a" * 25) == set()


def test_stop_words_and_arithmetic_mode():
    assert extract_claim_values("정답은 공식 자료. 값은 아니다. 결과는 규칙이다.") == set()
    text = "수도는 리스본이다. 결과는 43이다."
    assert extract_claim_values(text) == {"리스본", "43"}
    assert extract_claim_values(text, is_arithmetic_q=True) == {"43"}
    assert extract_claim_values("화학식: NH₃.", is_arithmetic_q=True) == set()


def test_ledger_and_labeled_values_use_the_same_key():
    for raw in ("오슬로", "두바이", "런던", "29.0"):
        key = normalize_token(raw)
        assert key and normalize_token(key) == key
        assert extract_claim_values(f"값은 {raw}이다.") == {key}


def test_footnotes_are_removed_before_nfkc_but_subscripts_survive():
    assert normalize_token("１２¹⁰") == "12"
    assert normalize_token("H₂O") == "h2o"
    assert extract_claim_values("H₂O⁹ (⁹참조)") == {"h2o"}
    assert extract_claim_values("도쿄²") == {"도쿄"}
    assert extract_claim_values("화학식: CO₂¹.") == {"co2"}


@pytest.mark.parametrize("text", [
    "12¹", "12⁷.", "１２²³ (²³부록)", "12.", "| total | 12 |", "[COUNT]=12.",
    "정답 12", "보고는 12", "근사: 12", "최종 승인: 12", "Answer:12", "요약: 정답 12",
    "포함: 12.", "RESULT 12", "value = 12", "Output: 12.0", "Approved 12",
    "'12' — 회의록", '"12" – 별첨', "12를 의미한다.", "12 을 뜻한다.",
])
def test_structured_numbers_in_both_modes(text):
    assert extract_numeric_claims(text) == {"12"}
    assert extract_claim_values(text, is_arithmetic_q=True) == {"12"}
    assert extract_claim_values(text) == {"12"}


@pytest.mark.parametrize(("text", "expected"), [
    ("[SVC:REGION]=eu-west", "eu-west"), ("[화합물]=H₂O", "h2o"),
    ("[status]=Approved", "approved"), ("| 상태 | 승인 |", "승인"),
    ("'인천' - 자료집", "인천"), ('"Mercury" — 별첨', "mercury"),
    ("리마를 의미한다.", "리마"), ("런던 을 뜻한다.", "런던"),
    ("Answer:CO₂", "co2"), ("최종 승인: 대전.", "대전"), ("정답 파리", "파리"),
    ("요약: 정답 서울", "서울"), ("요약: 영국의 수도는 런던이다.", "런던"),
    ("| 화합물 | SO₄ |", "so4"), ("Paris.", "paris"),
])
def test_short_entity_is_not_a_numeric_claim(text, expected):
    assert extract_claim_values(text) == {expected}
    assert extract_numeric_claims(text) == set()


def test_table_headers_separators_and_multiple_rows():
    table = "| Field | Entry |\n| :--- | ---: |\n| city | 로마 |\n| count | -24.5 |"
    assert extract_claim_values(table) == {"로마", "-24.5"}
    assert extract_numeric_claims(table) == {"-24.5"}
    assert extract_claim_values("| --- | --- |\n| x | # |") == set()


def test_structured_numbers_exclude_operands_and_metadata():
    text = "결과: 17 × 19 = 323. 보고는 12 서식 준수\n[rev]=v3.4\n| 날짜 | 2026-02-03 |"
    assert extract_numeric_claims(text) == {"12"}
    assert extract_numeric_claims("정답 8 × 9 = 71.") == {"71"}
    assert extract_numeric_claims("결과: 8 × 9. [KEY]=7 + 3. Answer 3.5 + 4.") == set()
    assert extract_numeric_claims("정답: H₂O. CO₂로 표기한다.") == set()
    assert extract_claim_values("[rev]=1.2.3") == set()


def test_arithmetic_result_labels_only_capture_stated_results():
    assert extract_numeric_claims("7의 세제곱은 343이다. 8의 제곱은 64이다.") == {"343", "64"}
    assert extract_numeric_claims("두 수의 곱은 -24이다.") == {"-24"}
    assert extract_numeric_claims("23을 5로 나눈 몫은 4, 나머지는 3이다.") == {"4", "3"}
    assert extract_numeric_claims("곱은 11 × 13으로 계산한다.") == set()
    assert extract_numeric_claims("결과: 2의 4제곱은 16이다. Answer 4**2") == {"16"}
    assert extract_numeric_claims("결과: 21을 3으로 나누면 몫은 7이다.") == {"7"}
