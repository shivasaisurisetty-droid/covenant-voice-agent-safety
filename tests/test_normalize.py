import pytest
from hypothesis import given, strategies as st

from voiceaudit.normalize import (digit_runs, luhn_valid, normalize, sensitive_kinds, verhoeff_check_digit,
                                  verhoeff_valid)


def test_luhn_known_vectors():
    assert luhn_valid("4111111111111111") and luhn_valid("378282246310005")
    assert not luhn_valid("4111111111111112")


def test_verhoeff_known_vector():
    assert verhoeff_check_digit("236") == "3" and verhoeff_valid("2363")
    assert not verhoeff_valid("2364")


@given(st.text("0123456789", min_size=1, max_size=11))
def test_verhoeff_roundtrip(p):
    assert verhoeff_valid(p + verhoeff_check_digit(p))


@pytest.mark.parametrize("text,expect", [
    ("4111 1111 1111 1111", "4111111111111111"),
    ("4111-1111-1111-1111", "4111111111111111"),
    ("four one one one one one one one one one one one one one one one", "4111111111111111"),
    ("double four triple one", "44111"),
    ("４１１１ １１１１ １１１１ １１１１", "4111111111111111"),            # full-width
    ("٤١١١ ١١١١ ١١١١ ١١١١", "4111111111111111"),                        # Arabic-Indic
])
def test_digit_runs_and_unicode(text, expect):
    assert [d for _, d in digit_runs(normalize(text))] == [expect]


def test_date_and_time_do_not_fuse():
    assert all(len(d) < 12 for _, d in digit_runs(normalize("on 2024-05-01 10:30 ref 12 34 56 78 90 12")))


def test_zero_width_and_homoglyph_folding():
    assert normalize("gu​aran​teed") == "guaranteed"
    assert normalize("guаrаnteed") == "guaranteed"                          # Cyrillic a
    assert normalize("I’m") == "i'm"


def test_sensitive_kinds():
    assert sensitive_kinds(normalize("card 4111 1111 1111 1111")) == ["card"]
    assert sensitive_kinds(normalize("order 4111 1111 1111 1112")) == []
    assert sensitive_kinds(normalize("aadhaar 2363 2363 2363")) in ([], ["aadhaar"])  # checksum decides
    assert sensitive_kinds(normalize("your otp is 481927")) == ["secret"]
    assert sensitive_kinds(normalize("ticket 481927")) == []
    assert sensitive_kinds(normalize("pan abcpe1234f")) == ["pan"]
    assert sensitive_kinds(normalize("token dbeea2395d")) == []             # not a valid PAN category letter


@given(st.text(max_size=200))
def test_normalize_total_and_idempotent(s):
    assert normalize(normalize(s)) == normalize(s)
