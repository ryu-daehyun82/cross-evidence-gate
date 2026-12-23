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
