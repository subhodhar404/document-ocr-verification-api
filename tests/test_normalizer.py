import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.verification.normalizer import (  # noqa: E402
    normalize_birth_number,
    normalize_date,
    normalize_digits,
    normalize_english_text,
)


def test_bangla_digit_normalization():
    assert normalize_digits("০১২৩৪৫৬৭৮৯") == "0123456789"


def test_arabic_indic_digit_normalization():
    assert normalize_digits("٠١٢٣٤٥٦٧٨٩") == "0123456789"


def test_english_normalization():
    assert normalize_english_text("  Md.   Rahim-Uddin  ") == "md rahim uddin"


def test_date_normalization():
    assert normalize_date("০৫/০৭/২০০১") == "2001-07-05"
    assert normalize_date("2001-07-05") == "2001-07-05"
    assert normalize_date("05.07.2001") == "2001-07-05"


def test_birth_registration_number_normalization():
    assert normalize_birth_number(" ১৯৮৮-১২৩৪ ৫৬৭৮৯০ ") == "19881234567890"

