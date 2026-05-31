"""Birth certificate OCR extraction and registry-backed verification flow."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

from app.config import Settings
from app.ocr.mock_provider import MockProvider
from app.ocr.tesseract_provider import TesseractProvider
from app.schemas import ExtractedFields, FieldComparison, VerificationResponse
from app.utils.image_io import ALLOWED_IMAGE_TYPES
from app.verification.matcher import compare_field, compare_registry_field
from app.verification.normalizer import (
    normalize_birth_number,
    normalize_date,
    normalize_digits,
    normalize_whitespace,
)
from app.verification.registry import REGISTRY_FIELDS, lookup_birth_registry_record

RAW_TEXT_LIMIT = 4000
BIRTH_NUMBER_PATTERN = re.compile(r"(?<!\d)(\d{17})(?!\d)")
BIRTH_NUMBER_GROUP_PATTERN = re.compile(r"(?<![\d/])(\d(?:[\d\s-]{0,30}\d))(?![\d/])")
DATE_PATTERN = re.compile(
    r"(?<!\d)("
    r"\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{4}"
    r"|"
    r"\d{4}[\/\-.]\d{1,2}[\/\-.]\d{1,2}"
    r")(?!\d)"
)
GENDER_PATTERN = re.compile(r"\b(third\s+gender|female|male|other)\b", re.IGNORECASE)

BIRTH_NUMBER_LABELS = [
    r"birth\s*registration\s*(number|no)",
    r"birth\s*certificate\s*(number|no)",
    r"registration\s*(number|no)",
    r"জন্ম\s*নিবন্ধন\s*(নম্বর|নং)",
    r"নিবন্ধন\s*(নম্বর|নং)",
]
DATE_OF_BIRTH_LABELS = [
    r"date\s*of\s*birth",
    r"birth\s*date",
    r"\bdob\b",
    r"জন্ম\s*তারিখ",
]
FULL_NAME_ENGLISH_LABELS = [
    r"full\s*name\s*\(?\s*english\s*\)?",
    r"english\s*name",
    r"applicant\s*name",
    r"^name\b",
]
FULL_NAME_BANGLA_LABELS = [
    r"full\s*name\s*\(?\s*bangla\s*\)?",
    r"bangla\s*name",
    r"বাংলা\s*নাম",
    r"নাম\s*\(?\s*বাংলা\s*\)?",
]
FATHER_NAME_LABELS = [r"father'?s?\s*name", r"\bfather\b", r"পিতার?\s*নাম", r"পিতা"]
MOTHER_NAME_LABELS = [r"mother'?s?\s*name", r"\bmother\b", r"মাতার?\s*নাম", r"মাতা"]
GENDER_LABELS = [r"\bsex\b", r"\bgender\b", r"লিঙ্গ"]
COMMON_LABEL_PATTERN = re.compile(
    r"birth\s*registration|date\s*of\s*birth|date\s*of\s*registration|"
    r"date\s*of\s*issuance|full\s*name|father|mother|sex|gender|"
    r"nationality|place\s*of\s*birth|present\s*address|permanent\s*address|"
    r"জন্ম|নিবন্ধন|নাম|পিতা|মাতা|লিঙ্গ",
    re.IGNORECASE,
)


def _empty_fields() -> ExtractedFields:
    return ExtractedFields()


def empty_failed_response(
    provider: str,
    message: str,
    failure_reason: str,
    status: str = "failed",
) -> VerificationResponse:
    """Build a stable failure response without changing client-facing fields."""
    return VerificationResponse(
        success=True,
        status=status,
        provider=provider,
        confidence=0.0,
        message=message,
        rawTextPreview="",
        extractedFields=_empty_fields(),
        fieldComparisons=[],
        failureReason=failure_reason,
    )


def _string(value: object) -> str:
    return unicodedata.normalize("NFC", normalize_whitespace(value))


def normalize_claimed_fields(claimed_fields: dict) -> dict:
    """Normalize submitted fields while preserving existing API field names."""
    birth_number = normalize_birth_number(
        claimed_fields.get("birthRegistrationNumber")
        or claimed_fields.get("birthCertificateNumber")
        or claimed_fields.get("birth_registration_number")
        or claimed_fields.get("birth_certificate_number")
        or ""
    )

    return {
        "birthRegistrationNumber": birth_number,
        "birthCertificateNumber": birth_number,
        "fullNameEnglish": _string(
            claimed_fields.get("fullNameEnglish")
            or claimed_fields.get("full_name_english")
        ),
        "fullNameBangla": _string(
            claimed_fields.get("fullNameBangla")
            or claimed_fields.get("full_name_bangla")
        ),
        "fatherName": _string(
            claimed_fields.get("fatherName") or claimed_fields.get("father_name")
        ),
        "motherName": _string(
            claimed_fields.get("motherName") or claimed_fields.get("mother_name")
        ),
        "dateOfBirth": normalize_date(
            claimed_fields.get("dateOfBirth") or claimed_fields.get("date_of_birth")
        ),
        "gender": _string(claimed_fields.get("gender")).lower(),
    }


def _lines(raw_text: str) -> list[str]:
    return [
        _string(line)
        for line in normalize_digits(raw_text).splitlines()
        if normalize_whitespace(line)
    ]


def _value_after_label(line: str) -> str:
    parts = re.split(r"[:：\-–—]\s*", line, maxsplit=1)
    return _string(parts[1]) if len(parts) > 1 else ""


def _patterns(patterns: list[str]) -> list[re.Pattern]:
    return [re.compile(pattern, re.IGNORECASE) for pattern in patterns]


def _matches_any(line: str, patterns: list[str]) -> bool:
    return any(pattern.search(line) for pattern in _patterns(patterns))


def _label_indexes(
    lines: Iterable[str],
    include_patterns: list[str],
    exclude_patterns: list[str] | None = None,
) -> list[int]:
    excludes = _patterns(exclude_patterns or [])
    includes = _patterns(include_patterns)
    indexes: list[int] = []

    for index, line in enumerate(lines):
        if any(pattern.search(line) for pattern in excludes):
            continue
        if any(pattern.search(line) for pattern in includes):
            indexes.append(index)

    return indexes


def _looks_like_label_only(line: str) -> bool:
    if not COMMON_LABEL_PATTERN.search(line):
        return False
    if BIRTH_NUMBER_PATTERN.search(line) or DATE_PATTERN.search(line):
        return False

    value = _value_after_label(line)
    if value and not COMMON_LABEL_PATTERN.search(value):
        return False

    return True


def _next_value_line(lines: list[str], index: int, max_offset: int = 2) -> str:
    for next_index in range(index + 1, min(len(lines), index + max_offset + 1)):
        line = lines[next_index]
        if not _looks_like_label_only(line):
            return line
    return ""


def _score_near_label(
    index: int,
    label_indexes: list[int],
    label_name: str,
    max_after: int = 2,
) -> tuple[int, str]:
    if not label_indexes:
        return 10, "standalone"

    if index in label_indexes:
        return 100, f"{label_name}_label_line"

    after_distances = [index - label_index for label_index in label_indexes]
    nearest_after = min(
        (distance for distance in after_distances if 0 < distance <= max_after),
        default=None,
    )
    if nearest_after is not None:
        return 90 - nearest_after, f"after_{label_name}_label"

    nearest_before = min(
        (-distance for distance in after_distances if -1 <= distance < 0),
        default=None,
    )
    if nearest_before is not None:
        return 40, f"before_{label_name}_label"

    return 0, "away_from_label"


def _candidate(
    value: object,
    line_number: int,
    source: str,
    score: int,
    raw_value: object = "",
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "value": _string(value),
        "lineNumber": line_number,
        "source": source,
        "score": score,
    }
    raw_text = _string(raw_value)
    if raw_text and raw_text != item["value"]:
        item["rawValue"] = raw_text
    return item


def _add_candidate(
    candidates: dict[str, list[dict[str, Any]]],
    key: str,
    candidate: dict[str, Any],
) -> None:
    if candidate.get("value"):
        candidates.setdefault(key, []).append(candidate)


def _sort_candidates(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda item: (-int(item.get("score", 0)), item["lineNumber"]))


def _has_bangla(value: str) -> bool:
    return any("\u0980" <= char <= "\u09ff" for char in value or "")


def _has_latin(value: str) -> bool:
    return any("a" <= char.lower() <= "z" for char in value or "")


NAME_LABEL_FRAGMENT_PATTERN = re.compile(
    r"full\s*name\s*\(?\s*english\s*\)?|"
    r"full\s*name\s*\(?\s*bangla\s*\)?|"
    r"english\s*name|bangla\s*name|applicant\s*name|"
    r"father'?s?\s*name|mother'?s?\s*name|"
    r"বাংলা\s*নাম|পিতার?\s*নাম|মাতার?\s*নাম",
    re.IGNORECASE,
)


def _clean_name_value(value: object) -> str:
    cleaned = NAME_LABEL_FRAGMENT_PATTERN.sub(" ", _string(value))
    cleaned = re.sub(r"[:：\-–—]+", " ", cleaned)
    return _string(cleaned)


def _split_english_bangla_name(value: object) -> tuple[str, str]:
    cleaned = _clean_name_value(value)
    if not cleaned:
        return "", ""

    bangla_indexes = [
        index for index, char in enumerate(cleaned) if "\u0980" <= char <= "\u09ff"
    ]
    if not bangla_indexes:
        return (cleaned, "") if _has_latin(cleaned) else ("", "")

    first_bangla = bangla_indexes[0]
    last_bangla = bangla_indexes[-1]
    english = _string(cleaned[:first_bangla])
    bangla = _string(cleaned[first_bangla:])
    trailing = _string(cleaned[last_bangla + 1 :])

    if not english and trailing and _has_latin(trailing):
        english = trailing
        bangla = _string(cleaned[: last_bangla + 1])
    elif english and trailing and _has_latin(trailing):
        bangla = _string(cleaned[first_bangla : last_bangla + 1])

    return english, bangla


def _split_two_names(value: object) -> tuple[str, str]:
    cleaned = _clean_name_value(value)
    if not cleaned:
        return "", ""

    separated = [
        _string(part)
        for part in re.split(r"\s{2,}|\s*[|]\s*", cleaned)
        if _string(part)
    ]
    if len(separated) >= 2:
        return separated[0], separated[1]

    tokens = cleaned.split()
    if len(tokens) < 3:
        return cleaned, ""

    split_at = len(tokens) // 2
    if len(tokens) % 2:
        first_token = tokens[0].rstrip(".").lower()
        if first_token in {"md", "mohammad", "mohammed", "muhammad", "sk", "sm"}:
            split_at = min(len(tokens) - 1, split_at + 1)

    return _string(" ".join(tokens[:split_at])), _string(" ".join(tokens[split_at:]))


def _birth_number_line_candidates(line: str) -> list[tuple[str, str]]:
    """Find 17-digit birth registration candidates without joining nearby dates."""
    matches: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add_candidate(raw_value: str) -> None:
        digits = normalize_birth_number(raw_value)
        if len(digits) == 17 and digits not in seen:
            seen.add(digits)
            matches.append((digits, _string(raw_value)))

    for match in BIRTH_NUMBER_PATTERN.finditer(line):
        add_candidate(match.group(1))

    line_without_dates = DATE_PATTERN.sub(" ", line)
    for match in BIRTH_NUMBER_GROUP_PATTERN.finditer(line_without_dates):
        add_candidate(match.group(1))

    return matches


def _extract_birth_number(
    lines: list[str],
    candidates: dict[str, list[dict[str, Any]]],
) -> str:
    """Extract the primary registry lookup key from OCR text."""
    label_indexes = _label_indexes(lines, BIRTH_NUMBER_LABELS)
    found: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    for index, line in enumerate(lines):
        for value, raw_value in _birth_number_line_candidates(line):
            seen_key = (value, index)
            if seen_key in seen:
                continue
            seen.add(seen_key)
            score, source = _score_near_label(
                index,
                label_indexes,
                "birth_registration_number",
            )
            candidate = _candidate(value, index + 1, source, score, raw_value=raw_value)
            found.append(candidate)

    if not found:
        return ""

    sorted_candidates = _sort_candidates(found)
    candidates["birthRegistrationNumber"] = sorted_candidates
    return str(sorted_candidates[0]["value"])


def _extract_date_of_birth(
    lines: list[str],
    candidates: dict[str, list[dict[str, Any]]],
) -> str:
    """Extract date of birth as supporting OCR data for debug/comparison paths."""
    label_indexes = _label_indexes(lines, DATE_OF_BIRTH_LABELS)
    found: list[dict[str, Any]] = []

    for index, line in enumerate(lines):
        for match in DATE_PATTERN.finditer(line):
            normalized_date = normalize_date(match.group(1))
            if not normalized_date:
                continue

            score, source = _score_near_label(
                index,
                label_indexes,
                "date_of_birth",
            )
            if label_indexes and score < 50:
                continue

            found.append(
                _candidate(
                    normalized_date,
                    index + 1,
                    source,
                    score,
                    raw_value=match.group(1),
                )
            )

    if not found:
        return ""

    sorted_candidates = _sort_candidates(found)
    candidates["dateOfBirth"] = sorted_candidates
    return str(sorted_candidates[0]["value"])


def _extract_name_by_label(
    lines: list[str],
    candidates: dict[str, list[dict[str, Any]]],
    *,
    field: str,
    labels: list[str],
    preferred_script: str,
    exclude_patterns: list[str] | None = None,
) -> str:
    """Extract a labeled name only when it matches the expected script."""
    excludes = _patterns(exclude_patterns or [])
    label_indexes = _label_indexes(lines, labels, exclude_patterns)

    for index in label_indexes:
        line = lines[index]
        if any(pattern.search(line) for pattern in excludes):
            continue

        value = _value_after_label(line) or _next_value_line(lines, index)
        if not value:
            continue

        english, bangla = _split_english_bangla_name(value)
        if preferred_script == "bangla":
            selected = bangla or (_clean_name_value(value) if _has_bangla(value) else "")
        else:
            selected = english or (_clean_name_value(value) if _has_latin(value) else "")

        if selected:
            _add_candidate(
                candidates,
                field,
                _candidate(selected, index + 1, f"after_{field}_label", 90),
            )
            return selected

    return ""


def _extract_full_names(
    lines: list[str],
    candidates: dict[str, list[dict[str, Any]]],
) -> tuple[str, str]:
    full_name_english = ""
    full_name_bangla = ""

    for index, line in enumerate(lines):
        has_english_label = _matches_any(line, FULL_NAME_ENGLISH_LABELS)
        has_bangla_label = _matches_any(line, FULL_NAME_BANGLA_LABELS)
        if not (has_english_label and has_bangla_label):
            continue

        value = _value_after_label(line) or _next_value_line(lines, index)
        english, bangla = _split_english_bangla_name(value)

        if english:
            full_name_english = english
            _add_candidate(
                candidates,
                "fullNameEnglish",
                _candidate(english, index + 1, "full_name_pair", 100),
            )
        if bangla:
            full_name_bangla = bangla
            _add_candidate(
                candidates,
                "fullNameBangla",
                _candidate(bangla, index + 1, "full_name_pair", 100),
            )
        if full_name_english or full_name_bangla:
            break

    if not full_name_english:
        full_name_english = _extract_name_by_label(
            lines,
            candidates,
            field="fullNameEnglish",
            labels=FULL_NAME_ENGLISH_LABELS,
            preferred_script="latin",
            exclude_patterns=FATHER_NAME_LABELS + MOTHER_NAME_LABELS,
        )

    if not full_name_bangla:
        full_name_bangla = _extract_name_by_label(
            lines,
            candidates,
            field="fullNameBangla",
            labels=FULL_NAME_BANGLA_LABELS,
            preferred_script="bangla",
            exclude_patterns=FATHER_NAME_LABELS + MOTHER_NAME_LABELS,
        )

    return full_name_english, full_name_bangla


def _extract_parent_names(
    lines: list[str],
    candidates: dict[str, list[dict[str, Any]]],
) -> tuple[str, str]:
    father_name = ""
    mother_name = ""

    for index, line in enumerate(lines):
        has_father_label = _matches_any(line, FATHER_NAME_LABELS)
        has_mother_label = _matches_any(line, MOTHER_NAME_LABELS)
        if not (has_father_label and has_mother_label):
            continue

        value = _value_after_label(line) or _next_value_line(lines, index)
        father, mother = _split_two_names(value)
        if father:
            father_name = father
            _add_candidate(
                candidates,
                "fatherName",
                _candidate(father, index + 1, "parent_name_pair", 100),
            )
        if mother:
            mother_name = mother
            _add_candidate(
                candidates,
                "motherName",
                _candidate(mother, index + 1, "parent_name_pair", 100),
            )
        if father_name or mother_name:
            break

    if not father_name:
        father_name = _extract_name_by_label(
            lines,
            candidates,
            field="fatherName",
            labels=FATHER_NAME_LABELS,
            preferred_script="latin",
            exclude_patterns=MOTHER_NAME_LABELS,
        )

    if not mother_name:
        mother_name = _extract_name_by_label(
            lines,
            candidates,
            field="motherName",
            labels=MOTHER_NAME_LABELS,
            preferred_script="latin",
            exclude_patterns=FATHER_NAME_LABELS,
        )

    return father_name, mother_name


def _extract_gender(lines: list[str]) -> str:
    label_indexes = _label_indexes(lines, GENDER_LABELS)
    found: list[dict[str, Any]] = []

    for index, line in enumerate(lines):
        for match in GENDER_PATTERN.finditer(line):
            score, source = _score_near_label(index, label_indexes, "gender")
            if label_indexes and score < 50:
                continue
            found.append(_candidate(match.group(1).lower(), index + 1, source, score))

    if not found:
        return ""

    selected = str(_sort_candidates(found)[0]["value"]).lower()
    return "other" if selected == "third gender" else selected


def extract_fields_with_candidates(
    raw_text: str,
) -> tuple[ExtractedFields, dict[str, list[dict[str, Any]]]]:
    """Extract useful OCR fields and keep ranked candidates for diagnostics."""
    lines = _lines(raw_text)
    candidates: dict[str, list[dict[str, Any]]] = {}

    birth_number = _extract_birth_number(lines, candidates)
    date_of_birth = _extract_date_of_birth(lines, candidates)
    full_name_english, full_name_bangla = _extract_full_names(lines, candidates)
    father_name, mother_name = _extract_parent_names(lines, candidates)
    gender = _extract_gender(lines)

    fields = ExtractedFields(
        birthRegistrationNumber=birth_number,
        birthCertificateNumber=birth_number,
        fullNameEnglish=full_name_english,
        fullNameBangla=full_name_bangla,
        fatherName=father_name,
        motherName=mother_name,
        dateOfBirth=date_of_birth,
        gender=gender,
    )
    return fields, candidates


def extract_fields_from_text(raw_text: str) -> ExtractedFields:
    extracted_fields, _ = extract_fields_with_candidates(raw_text)
    return extracted_fields


def _field_value(fields: ExtractedFields, field: str) -> str:
    return getattr(fields, field, "") or ""


def build_field_comparisons(
    claimed_fields: dict,
    extracted_fields: ExtractedFields,
    confidence: float,
) -> list[FieldComparison]:
    """Compare submitted fields against OCR-extracted fields."""
    fields_to_check = [
        "birthRegistrationNumber",
        "dateOfBirth",
        "fullNameEnglish",
        "fullNameBangla",
        "fatherName",
        "motherName",
        "gender",
    ]

    comparisons: list[FieldComparison] = []
    for field in fields_to_check:
        if field == "fullNameBangla" and not claimed_fields.get(field):
            continue
        if field == "gender" and not claimed_fields.get(field):
            continue
        comparisons.append(
            compare_field(
                field,
                claimed_fields.get(field, ""),
                _field_value(extracted_fields, field),
                confidence,
            )
        )

    return comparisons


def build_registry_field_comparisons(
    claimed_fields: dict,
    registry_record: dict[str, str],
    confidence: float = 1.0,
) -> list[FieldComparison]:
    """Compare submitted fields against the trusted registry record."""
    comparisons: list[FieldComparison] = []
    for field in REGISTRY_FIELDS:
        comparisons.append(
            compare_registry_field(
                field,
                claimed_fields.get(field, ""),
                registry_record.get(field, ""),
                confidence,
            )
        )

    return comparisons


def evaluate_registry_verification(
    comparisons: list[FieldComparison],
    debug: bool = False,
) -> tuple[str, str, str]:
    """Evaluate the strict registry-backed comparison result."""
    required_fields = [
        "birthRegistrationNumber",
        "dateOfBirth",
        "fullNameEnglish",
        "fullNameBangla",
        "gender",
        "fatherName",
        "motherName",
    ]

    critical_comparisons = [
        item
        for item in comparisons
        if item.field in required_fields or item.submittedValue
    ]
    mismatches = [
        item
        for item in critical_comparisons
        if not item.matched
    ]

    if mismatches:
        message = "Birth certificate information does not match submitted fields."
        if debug:
            fields = ", ".join(item.field for item in mismatches)
            message = f"{message} Mismatched registry fields: {fields}."
        return "mismatch", message, "REGISTRY_MISMATCH"

    if not critical_comparisons or not all(
        item.matched for item in critical_comparisons
    ):
        return (
            "mismatch",
            "Birth certificate information does not match submitted fields.",
            "REGISTRY_MISMATCH",
        )

    return (
        "passed",
        "Birth certificate information matched the registry record.",
        "",
    )


def evaluate_verification(
    claimed_fields: dict,
    extracted_fields: ExtractedFields,
    comparisons: list[FieldComparison],
    confidence: float,
    min_confidence: float,
    debug: bool = False,
) -> tuple[str, str, str]:
    """Evaluate OCR-only comparisons used by the mock provider path."""
    if confidence < min_confidence:
        return (
            "low_confidence",
            "The document text could not be verified confidently.",
            "low_ocr_confidence",
        )

    critical_fields = [
        "birthRegistrationNumber",
        "dateOfBirth",
        "fatherName",
        "motherName",
    ]

    if claimed_fields.get("fullNameEnglish"):
        critical_fields.append("fullNameEnglish")
    if claimed_fields.get("fullNameBangla"):
        critical_fields.append("fullNameBangla")
    if claimed_fields.get("gender"):
        critical_fields.append("gender")

    critical_comparisons = [
        item
        for item in comparisons
        if item.field in critical_fields and item.submittedValue
    ]

    missing_or_unchecked = [
        item
        for item in critical_comparisons
        if item.note in {"not_extracted", "script_not_comparable"}
    ]
    if missing_or_unchecked:
        message = (
            "Required certificate fields could not be extracted. Please check the "
            "document format or upload a clearer image."
        )
        if debug:
            missing_fields = ", ".join(item.field for item in missing_or_unchecked)
            message = f"{message} Missing fields: {missing_fields}."
        return (
            "low_confidence",
            message,
            "critical_field_missing",
        )

    mismatches = [
        item
        for item in critical_comparisons
        if not item.matched
    ]
    if mismatches:
        message = "Birth certificate information does not match submitted fields."
        if debug:
            mismatched_fields = ", ".join(item.field for item in mismatches)
            message = f"{message} Mismatched fields: {mismatched_fields}."
        return (
            "mismatch",
            message,
            "FIELD_MISMATCH",
        )

    if not critical_comparisons or not all(item.matched for item in critical_comparisons):
        message = (
            "Required certificate fields could not be extracted. Please check the "
            "document format or upload a clearer image."
        )
        return (
            "low_confidence",
            message,
            "critical_field_missing",
        )

    return (
        "passed",
        "Birth certificate information matched submitted fields.",
        "",
    )


def _response_from_parts(
    *,
    status: str,
    provider: str,
    confidence: float,
    message: str,
    raw_text: str,
    extracted_fields: ExtractedFields,
    comparisons: list[FieldComparison],
    failure_reason: str = "",
    extraction_candidates: dict[str, list[dict[str, Any]]] | None = None,
    debug: bool = False,
) -> VerificationResponse:
    """Build the public response and redact debug-only OCR data by default."""
    safe_comparisons = comparisons if debug else [
        FieldComparison(
            field=item.field,
            submittedValue=item.submittedValue,
            extractedValue="",
            matched=item.matched,
            confidence=item.confidence,
            note=item.note,
        )
        for item in comparisons
    ]

    return VerificationResponse(
        success=True,
        status=status,
        provider=provider,
        confidence=round(max(0.0, min(1.0, confidence)), 4),
        message=message,
        rawTextPreview=normalize_whitespace(raw_text)[:RAW_TEXT_LIMIT] if debug else "",
        extractedFields=extracted_fields if debug else _empty_fields(),
        fieldComparisons=safe_comparisons,
        failureReason=failure_reason,
        extractionCandidates=extraction_candidates if debug else {},
    )


def _verify_with_registry(
    *,
    claimed_fields: dict,
    extracted_fields: ExtractedFields,
    extraction_candidates: dict[str, list[dict[str, Any]]],
    raw_text: str,
    provider: str,
    confidence: float,
    settings: Settings,
) -> VerificationResponse:
    """Verify the OCR-read birth number, then compare claims to registry data."""
    debug = bool(getattr(settings, "debug", False))
    extracted_birth_number = normalize_birth_number(
        extracted_fields.birthRegistrationNumber
        or extracted_fields.birthCertificateNumber
    )
    claimed_birth_number = normalize_birth_number(
        claimed_fields.get("birthRegistrationNumber")
        or claimed_fields.get("birthCertificateNumber")
    )

    # OCR must read the birth number before any registry lookup can be trusted.
    if not extracted_birth_number:
        return _response_from_parts(
            status="unreadable",
            provider=provider,
            confidence=confidence,
            message=(
                "Birth registration number could not be read. Please upload a "
                "clearer image."
            ),
            raw_text=raw_text,
            extracted_fields=extracted_fields,
            comparisons=[],
            failure_reason="CRITICAL_FIELD_MISSING",
            extraction_candidates=extraction_candidates,
            debug=debug,
        )

    birth_number_comparison = compare_field(
        "birthRegistrationNumber",
        claimed_birth_number,
        extracted_birth_number,
        confidence,
    )

    if not birth_number_comparison.matched:
        return _response_from_parts(
            status="mismatch",
            provider=provider,
            confidence=confidence,
            message="Birth certificate information does not match submitted fields.",
            raw_text=raw_text,
            extracted_fields=extracted_fields,
            comparisons=[birth_number_comparison],
            failure_reason="FIELD_MISMATCH",
            extraction_candidates=extraction_candidates,
            debug=debug,
        )

    # Registry matching avoids relying on fragile full-field OCR extraction.
    registry_record = lookup_birth_registry_record(extracted_birth_number, settings)
    if not registry_record:
        return _response_from_parts(
            status="not_found",
            provider=provider,
            confidence=confidence,
            message="Birth registration record could not be found.",
            raw_text=raw_text,
            extracted_fields=extracted_fields,
            comparisons=[birth_number_comparison],
            failure_reason="REGISTRY_RECORD_NOT_FOUND",
            extraction_candidates=extraction_candidates,
            debug=debug,
        )

    registry_comparisons = build_registry_field_comparisons(
        claimed_fields,
        registry_record,
        1.0,
    )
    status, message, failure_reason = evaluate_registry_verification(
        registry_comparisons,
        debug,
    )

    return _response_from_parts(
        status=status,
        provider=provider,
        confidence=confidence,
        message=message,
        raw_text=raw_text,
        extracted_fields=extracted_fields,
        comparisons=registry_comparisons,
        failure_reason=failure_reason,
        extraction_candidates=extraction_candidates,
        debug=debug,
    )


def _verify_with_mock(claimed_fields: dict, settings: Settings) -> VerificationResponse:
    """Run deterministic mock responses for local integration checks."""
    provider = MockProvider(settings.mock_force_status)
    extracted_fields = provider.build_extracted_fields(claimed_fields)
    confidence = 0.99

    if provider.force_status == "low_confidence":
        confidence = 0.35
    elif provider.force_status in {"unreadable", "failed"}:
        confidence = 0.0

    comparisons = build_field_comparisons(claimed_fields, extracted_fields, confidence)
    raw_text = provider.build_raw_text(extracted_fields)

    if provider.force_status == "unreadable":
        return _response_from_parts(
            status="unreadable",
            provider=provider.provider_name,
            confidence=0.0,
            message="The document could not be read clearly.",
            raw_text="",
            extracted_fields=extracted_fields,
            comparisons=comparisons,
            failure_reason="mock_unreadable",
        )

    if provider.force_status == "failed":
        return _response_from_parts(
            status="failed",
            provider=provider.provider_name,
            confidence=0.0,
            message="Mock provider forced a failed result.",
            raw_text="",
            extracted_fields=extracted_fields,
            comparisons=comparisons,
            failure_reason="mock_forced_failure",
        )

    if provider.force_status in {"passed", "mismatch", "low_confidence"}:
        status, message, failure_reason = evaluate_verification(
            claimed_fields,
            extracted_fields,
            comparisons,
            confidence,
            settings.min_ocr_confidence,
            getattr(settings, "debug", False),
        )
        return _response_from_parts(
            status=status,
            provider=provider.provider_name,
            confidence=confidence,
            message=message,
            raw_text=raw_text,
            extracted_fields=extracted_fields,
            comparisons=comparisons,
            failure_reason=failure_reason,
            debug=getattr(settings, "debug", False),
        )

    return empty_failed_response(
        provider=provider.provider_name,
        message="Unsupported mock status.",
        failure_reason="unsupported_mock_status",
    )


def verify_birth_certificate_bytes(
    *,
    file_bytes: bytes,
    content_type: str,
    filename: str,
    claimed_fields: dict,
    settings: Settings,
) -> VerificationResponse:
    """Validate an upload, run OCR, and return a stable verification response."""
    provider_name = settings.provider_name
    normalized_claimed_fields = normalize_claimed_fields(claimed_fields)
    normalized_content_type = (content_type or "").lower().split(";")[0].strip()

    if len(file_bytes or b"") > settings.max_image_bytes:
        return empty_failed_response(
            provider=provider_name,
            message="Uploaded document exceeds the maximum allowed size.",
            failure_reason="file_too_large",
        )

    if normalized_content_type == "application/pdf" or filename.lower().endswith(".pdf"):
        return empty_failed_response(
            provider=provider_name,
            message="PDF birth certificate OCR is not supported yet. Upload a clear image.",
            failure_reason="unsupported_file_type",
        )

    if normalized_content_type not in ALLOWED_IMAGE_TYPES:
        return empty_failed_response(
            provider=provider_name,
            message="Unsupported document image type.",
            failure_reason="unsupported_file_type",
        )

    # Mock mode remains isolated from the Tesseract-backed verification path.
    if provider_name == "mock":
        return _verify_with_mock(normalized_claimed_fields, settings)

    provider = TesseractProvider(settings)
    ocr_result = provider.extract_text(file_bytes, normalized_content_type)

    if ocr_result.failure_reason == "unreadable_image":
        return empty_failed_response(
            provider=ocr_result.provider,
            message="The document could not be read clearly. Please upload a clearer image.",
            failure_reason="unreadable_image",
            status="unreadable",
        )

    if ocr_result.failure_reason:
        return empty_failed_response(
            provider=ocr_result.provider,
            message=ocr_result.message
            or "OCR provider is unavailable. Please try again later.",
            failure_reason=ocr_result.failure_reason,
        )

    raw_text = ocr_result.raw_text or ""
    if not normalize_whitespace(raw_text):
        return empty_failed_response(
            provider=ocr_result.provider,
            message="The document could not be read clearly. Please upload a clearer image.",
            failure_reason="no_text_detected",
            status="unreadable",
        )

    # Full-field OCR is supporting/debug data; registry verification uses the ID.
    extracted_fields, extraction_candidates = extract_fields_with_candidates(raw_text)
    return _verify_with_registry(
        claimed_fields=normalized_claimed_fields,
        extracted_fields=extracted_fields,
        extraction_candidates=extraction_candidates,
        raw_text=raw_text,
        provider=ocr_result.provider,
        confidence=ocr_result.confidence,
        settings=settings,
    )
