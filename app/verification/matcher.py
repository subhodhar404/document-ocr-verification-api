"""Strict field matching helpers for OCR and registry comparisons."""

from difflib import SequenceMatcher

from app.schemas import FieldComparison
from app.verification.normalizer import (
    normalize_bangla_text,
    normalize_birth_number,
    normalize_date,
    normalize_english_text,
    normalize_whitespace,
)


NAME_FIELDS = {"fullNameEnglish", "fullNameBangla", "fatherName", "motherName"}
BIRTH_NUMBER_FIELDS = {"birthRegistrationNumber", "birthCertificateNumber"}


def has_bangla(value: str) -> bool:
    return any("\u0980" <= char <= "\u09ff" for char in value or "")


def has_latin(value: str) -> bool:
    return any(("a" <= char.lower() <= "z") for char in value or "")


def _similarity(first_value: str, second_value: str) -> float:
    if not first_value or not second_value:
        return 0.0

    if first_value == second_value:
        return 1.0

    return SequenceMatcher(None, first_value, second_value).ratio()


def _normalize_name_pair(field: str, submitted_value: str, extracted_value: str):
    """Normalize names only when both values are in a comparable script."""
    submitted_has_bangla = has_bangla(submitted_value)
    extracted_has_bangla = has_bangla(extracted_value)
    submitted_has_latin = has_latin(submitted_value)
    extracted_has_latin = has_latin(extracted_value)

    if field == "fullNameBangla":
        if submitted_has_latin or extracted_has_latin:
            return "", "", "script_not_comparable"
        return (
            normalize_bangla_text(submitted_value),
            normalize_bangla_text(extracted_value),
            "",
        )

    if field == "fullNameEnglish":
        if submitted_has_bangla or extracted_has_bangla:
            return "", "", "script_not_comparable"
        return (
            normalize_english_text(submitted_value),
            normalize_english_text(extracted_value),
            "",
        )

    if submitted_has_bangla and extracted_has_bangla:
        return (
            normalize_bangla_text(submitted_value),
            normalize_bangla_text(extracted_value),
            "",
        )

    if submitted_has_latin and extracted_has_latin:
        return (
            normalize_english_text(submitted_value),
            normalize_english_text(extracted_value),
            "",
        )

    if submitted_has_bangla != extracted_has_bangla:
        # No transliteration is attempted; mixed-script values require review.
        return "", "", "script_not_comparable"

    return (
        normalize_english_text(submitted_value),
        normalize_english_text(extracted_value),
        "",
    )


def compare_field(
    field: str,
    submitted_value: object,
    extracted_value: object,
    confidence: float,
) -> FieldComparison:
    """Compare a submitted field with an OCR-extracted field."""
    submitted_raw = normalize_whitespace(submitted_value)
    extracted_raw = normalize_whitespace(extracted_value)
    safe_confidence = max(0.0, min(1.0, float(confidence or 0.0)))

    if not submitted_raw:
        return FieldComparison(
            field=field,
            submittedValue="",
            extractedValue=extracted_raw,
            matched=True,
            confidence=1.0,
            note="optional_field_not_submitted",
        )

    if not extracted_raw:
        return FieldComparison(
            field=field,
            submittedValue=submitted_raw,
            extractedValue="",
            matched=False,
            confidence=0.0,
            note="not_extracted",
        )

    if field in BIRTH_NUMBER_FIELDS:
        submitted = normalize_birth_number(submitted_raw)
        extracted = normalize_birth_number(extracted_raw)
        matched = bool(submitted and submitted == extracted)
        return FieldComparison(
            field=field,
            submittedValue=submitted,
            extractedValue=extracted,
            matched=matched,
            confidence=safe_confidence,
            note="" if matched else "birth_number_mismatch",
        )

    if field == "dateOfBirth":
        submitted = normalize_date(submitted_raw)
        extracted = normalize_date(extracted_raw)
        matched = bool(submitted and submitted == extracted)
        return FieldComparison(
            field=field,
            submittedValue=submitted,
            extractedValue=extracted,
            matched=matched,
            confidence=safe_confidence,
            note="" if matched else "date_of_birth_mismatch",
        )

    if field == "gender":
        submitted = normalize_english_text(submitted_raw)
        extracted = normalize_english_text(extracted_raw)
        matched = bool(submitted and submitted == extracted)
        return FieldComparison(
            field=field,
            submittedValue=submitted,
            extractedValue=extracted,
            matched=matched,
            confidence=safe_confidence,
            note="" if matched else "gender_mismatch",
        )

    if field in NAME_FIELDS:
        submitted, extracted, note = _normalize_name_pair(
            field, submitted_raw, extracted_raw
        )
        if note:
            return FieldComparison(
                field=field,
                submittedValue=submitted_raw,
                extractedValue=extracted_raw,
                matched=False,
                confidence=0.0,
                note=note,
            )

        similarity = _similarity(submitted, extracted)
        matched = similarity >= 0.9
        return FieldComparison(
            field=field,
            submittedValue=submitted_raw,
            extractedValue=extracted_raw,
            matched=matched,
            confidence=round(min(safe_confidence, similarity), 4),
            note="" if matched else "name_mismatch",
        )

    submitted = normalize_english_text(submitted_raw)
    extracted = normalize_english_text(extracted_raw)
    matched = submitted == extracted
    return FieldComparison(
        field=field,
        submittedValue=submitted_raw,
        extractedValue=extracted_raw,
        matched=matched,
        confidence=safe_confidence,
        note="" if matched else "value_mismatch",
    )


def compare_registry_field(
    field: str,
    submitted_value: object,
    registry_value: object,
    confidence: float = 1.0,
) -> FieldComparison:
    """Strictly compare a submitted field with a registry-backed value."""
    submitted_raw = normalize_whitespace(submitted_value)
    registry_raw = normalize_whitespace(registry_value)
    safe_confidence = max(0.0, min(1.0, float(confidence or 0.0)))

    if not submitted_raw:
        return FieldComparison(
            field=field,
            submittedValue="",
            extractedValue=registry_raw,
            matched=False,
            confidence=0.0,
            note="submitted_field_missing",
        )

    if not registry_raw:
        return FieldComparison(
            field=field,
            submittedValue=submitted_raw,
            extractedValue="",
            matched=False,
            confidence=0.0,
            note="registry_field_missing",
        )

    if field in BIRTH_NUMBER_FIELDS:
        submitted = normalize_birth_number(submitted_raw)
        registry = normalize_birth_number(registry_raw)
        matched = bool(submitted and submitted == registry)
        return FieldComparison(
            field=field,
            submittedValue=submitted,
            extractedValue=registry,
            matched=matched,
            confidence=safe_confidence,
            note="" if matched else "birth_number_mismatch",
        )

    if field == "dateOfBirth":
        submitted = normalize_date(submitted_raw)
        registry = normalize_date(registry_raw)
        matched = bool(submitted and submitted == registry)
        return FieldComparison(
            field=field,
            submittedValue=submitted,
            extractedValue=registry,
            matched=matched,
            confidence=safe_confidence,
            note="" if matched else "date_of_birth_mismatch",
        )

    if field == "gender":
        submitted = normalize_english_text(submitted_raw)
        registry = normalize_english_text(registry_raw)
        matched = bool(submitted and submitted == registry)
        return FieldComparison(
            field=field,
            submittedValue=submitted,
            extractedValue=registry,
            matched=matched,
            confidence=safe_confidence,
            note="" if matched else "gender_mismatch",
        )

    if field in NAME_FIELDS:
        submitted, registry, note = _normalize_name_pair(
            field, submitted_raw, registry_raw
        )
        if note:
            return FieldComparison(
                field=field,
                submittedValue=submitted_raw,
                extractedValue=registry_raw,
                matched=False,
                confidence=0.0,
                note=note,
            )

        matched = bool(submitted and submitted == registry)
        return FieldComparison(
            field=field,
            submittedValue=submitted_raw,
            extractedValue=registry_raw,
            matched=matched,
            confidence=safe_confidence if matched else 0.0,
            note="" if matched else "registry_mismatch",
        )

    submitted = normalize_english_text(submitted_raw)
    registry = normalize_english_text(registry_raw)
    matched = bool(submitted and submitted == registry)
    return FieldComparison(
        field=field,
        submittedValue=submitted_raw,
        extractedValue=registry_raw,
        matched=matched,
        confidence=safe_confidence if matched else 0.0,
        note="" if matched else "registry_mismatch",
    )
