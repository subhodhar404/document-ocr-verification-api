import sys
from pathlib import Path
from types import SimpleNamespace
from io import BytesIO

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from app.ocr.base import OcrReadResult  # noqa: E402
from app.ocr.tesseract_provider import TesseractProvider  # noqa: E402
from app.schemas import ExtractedFields  # noqa: E402
from app.verification.birth_certificate import (  # noqa: E402
    build_field_comparisons,
    evaluate_verification,
    extract_fields_from_text,
    extract_fields_with_candidates,
    normalize_claimed_fields,
    verify_birth_certificate_bytes,
)
from app.verification.matcher import compare_field  # noqa: E402


def _settings(provider="tesseract", min_confidence=0.65, debug=False):
    return SimpleNamespace(
        provider_name=provider,
        mock_force_status="passed",
        min_ocr_confidence=min_confidence,
        max_image_bytes=8 * 1024 * 1024,
        tesseract_cmd="",
        tesseract_langs="ben+eng",
        strict_matching=True,
        birth_registry_data_file="",
        debug=debug,
    )


def _claimed():
    return normalize_claimed_fields(
        {
            "birthRegistrationNumber": "20001234567890123",
            "fullNameEnglish": "Rahim Uddin",
            "fatherName": "Karim Uddin",
            "motherName": "Amena Begum",
            "dateOfBirth": "2001-07-05",
            "gender": "male",
        }
    )


SAMPLE_OCR_TEXT = """
Date of Registration Birth Registration Number Date of Issuance
08/12/2024 20052692052156983 08/12/2024
Full Name (English) Full Name (Bangla)
Sharmin Noor শারমিন নুর
Date of Birth Sex
01/04/1991 Female
Father's Name Mother's Name
Sabbir Islam Mourmita Hossain
Nationality Place of Birth
Bangladeshi Sylhet, Bangladesh
Present Address Permanent Address
Sylhet, Moulvibazar, Burichang Same as present address
"""


def _sample_claimed():
    return normalize_claimed_fields(
        {
            "birthRegistrationNumber": "20052692052156983",
            "fullNameEnglish": "Sharmin Noor",
            "fullNameBangla": "শারমিন নুর",
            "dateOfBirth": "1991-04-01",
            "gender": "female",
            "fatherName": "Sabbir Islam",
            "motherName": "Mourmita Hossain",
        }
    )


def _registry_claimed(overrides=None):
    fields = {
        "birthRegistrationNumber": "20141000000000014",
        "fullNameEnglish": "Tanvir Hasan",
        "fullNameBangla": "\u09a4\u09be\u09a8\u09ad\u09c0\u09b0 \u09b9\u09be\u09b8\u09be\u09a8",
        "dateOfBirth": "2003-12-12",
        "gender": "male",
        "fatherName": "Md Abdul Haque Patwary",
        "motherName": "Kohinoor Kazmin",
    }
    fields.update(overrides or {})
    return normalize_claimed_fields(fields)


def _png_bytes():
    output = BytesIO()
    Image.new("RGB", (24, 24), "white").save(output, format="PNG")
    return output.getvalue()


def _patch_ocr(monkeypatch, raw_text, confidence=0.91):
    def fake_extract_text(self, file_bytes, content_type):
        return OcrReadResult(
            provider=self.provider_name,
            raw_text=raw_text,
            confidence=confidence,
            failure_reason="",
            message="",
        )

    monkeypatch.setattr(TesseractProvider, "extract_text", fake_extract_text)


PARTIAL_REGISTRY_OCR_TEXT = """
Government of Bangladesh
Birth Registration Number
20141000000000014
Sex
Male
"""


def test_birth_registration_number_exact_match():
    comparison = compare_field(
        "birthRegistrationNumber",
        "২০০০১২৩৪৫৬৭৮৯০১২৩",
        "20001234567890123",
        0.98,
    )

    assert comparison.matched is True
    assert comparison.submittedValue == "20001234567890123"


def test_extracts_two_row_birth_certificate_layout():
    extracted = extract_fields_from_text(SAMPLE_OCR_TEXT)

    assert extracted.birthRegistrationNumber == "20052692052156983"
    assert extracted.birthCertificateNumber == "20052692052156983"
    assert extracted.fullNameEnglish == "Sharmin Noor"
    assert extracted.fullNameBangla == "শারমিন নুর"
    assert extracted.dateOfBirth == "1991-04-01"
    assert extracted.gender == "female"
    assert extracted.fatherName == "Sabbir Islam"
    assert extracted.motherName == "Mourmita Hossain"


def test_sample_ocr_text_matches_claimed_fields():
    claimed = _sample_claimed()
    extracted = extract_fields_from_text(SAMPLE_OCR_TEXT)
    comparisons = build_field_comparisons(claimed, extracted, 0.913)

    assert comparisons
    assert all(item.matched for item in comparisons)


def test_birth_number_candidates_do_not_concatenate_dates():
    extracted, candidates = extract_fields_with_candidates(SAMPLE_OCR_TEXT)

    assert extracted.birthRegistrationNumber == "20052692052156983"
    assert candidates["birthRegistrationNumber"][0]["value"] == "20052692052156983"
    assert all(
        item["value"] != "20242005269205215698308"
        for item in candidates["birthRegistrationNumber"]
    )


def test_birth_number_mismatch_returns_field_mismatch():
    claimed = _sample_claimed()
    claimed["birthRegistrationNumber"] = "20071000000000027"
    claimed["birthCertificateNumber"] = "20071000000000027"
    extracted = extract_fields_from_text(SAMPLE_OCR_TEXT)
    comparisons = build_field_comparisons(claimed, extracted, 0.913)

    status, message, failure_reason = evaluate_verification(
        claimed, extracted, comparisons, 0.913, 0.65, True
    )

    assert status == "mismatch"
    assert failure_reason == "FIELD_MISMATCH"
    assert "birthRegistrationNumber" in message


def test_dob_mismatch_returns_mismatch():
    claimed = _claimed()
    extracted = ExtractedFields(
        birthRegistrationNumber=claimed["birthRegistrationNumber"],
        birthCertificateNumber=claimed["birthRegistrationNumber"],
        fullNameEnglish=claimed["fullNameEnglish"],
        fatherName=claimed["fatherName"],
        motherName=claimed["motherName"],
        dateOfBirth="2001-07-06",
        gender=claimed["gender"],
    )
    comparisons = build_field_comparisons(claimed, extracted, 0.95)

    status, _, _ = evaluate_verification(claimed, extracted, comparisons, 0.95, 0.65)

    assert status == "mismatch"


def test_missing_critical_field_returns_low_confidence():
    claimed = _claimed()
    extracted = ExtractedFields(
        birthRegistrationNumber=claimed["birthRegistrationNumber"],
        birthCertificateNumber=claimed["birthRegistrationNumber"],
        dateOfBirth=claimed["dateOfBirth"],
    )
    comparisons = build_field_comparisons(claimed, extracted, 0.95)

    status, _, failure_reason = evaluate_verification(
        claimed, extracted, comparisons, 0.95, 0.65
    )

    assert status == "low_confidence"
    assert failure_reason == "critical_field_missing"


def test_unreadable_image_returns_unreadable():
    response = verify_birth_certificate_bytes(
        file_bytes=b"not an image",
        content_type="image/png",
        filename="birth.png",
        claimed_fields=_claimed(),
        settings=_settings(),
    )

    assert response.status == "unreadable"
    assert response.failureReason == "unreadable_image"


def test_registry_match_passes_when_ocr_only_extracts_birth_number(monkeypatch):
    _patch_ocr(monkeypatch, PARTIAL_REGISTRY_OCR_TEXT)

    response = verify_birth_certificate_bytes(
        file_bytes=_png_bytes(),
        content_type="image/png",
        filename="birth.png",
        claimed_fields=_registry_claimed(),
        settings=_settings(debug=True),
    )

    assert response.status == "passed"
    assert response.failureReason == ""
    assert response.extractedFields.birthRegistrationNumber == "20141000000000014"
    assert response.extractedFields.fullNameEnglish == ""
    assert all(item.matched for item in response.fieldComparisons)


def test_registry_birth_number_mismatch_fails_before_registry(monkeypatch):
    _patch_ocr(monkeypatch, PARTIAL_REGISTRY_OCR_TEXT)

    response = verify_birth_certificate_bytes(
        file_bytes=_png_bytes(),
        content_type="image/png",
        filename="birth.png",
        claimed_fields=_registry_claimed(
            {"birthRegistrationNumber": "20071000000000027"}
        ),
        settings=_settings(debug=True),
    )

    assert response.status == "mismatch"
    assert response.failureReason == "FIELD_MISMATCH"
    assert response.fieldComparisons[0].field == "birthRegistrationNumber"


def test_registry_record_not_found(monkeypatch):
    _patch_ocr(
        monkeypatch,
        "Birth Registration Number\n29991000000000099\nSex\nMale",
    )

    response = verify_birth_certificate_bytes(
        file_bytes=_png_bytes(),
        content_type="image/png",
        filename="birth.png",
        claimed_fields=_registry_claimed(
            {"birthRegistrationNumber": "29991000000000099"}
        ),
        settings=_settings(debug=True),
    )

    assert response.status == "not_found"
    assert response.failureReason == "REGISTRY_RECORD_NOT_FOUND"


def test_registry_mismatch_uses_registry_fields(monkeypatch):
    _patch_ocr(monkeypatch, PARTIAL_REGISTRY_OCR_TEXT)

    response = verify_birth_certificate_bytes(
        file_bytes=_png_bytes(),
        content_type="image/png",
        filename="birth.png",
        claimed_fields=_registry_claimed({"fullNameEnglish": "Wrong Name"}),
        settings=_settings(debug=True),
    )

    assert response.status == "mismatch"
    assert response.failureReason == "REGISTRY_MISMATCH"
    mismatched_fields = {
        item.field for item in response.fieldComparisons if not item.matched
    }
    assert "fullNameEnglish" in mismatched_fields


def test_missing_ocr_birth_number_is_unreadable(monkeypatch):
    _patch_ocr(monkeypatch, "Sex\nMale\nDate of Birth\n12/12/2003")

    response = verify_birth_certificate_bytes(
        file_bytes=_png_bytes(),
        content_type="image/png",
        filename="birth.png",
        claimed_fields=_registry_claimed(),
        settings=_settings(debug=True),
    )

    assert response.status == "unreadable"
    assert response.failureReason == "CRITICAL_FIELD_MISSING"
