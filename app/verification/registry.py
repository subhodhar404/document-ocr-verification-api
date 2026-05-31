"""Demo registry support for the current birth certificate verifier."""

from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.verification.normalizer import (
    normalize_birth_number,
    normalize_date,
    normalize_whitespace,
)


DEFAULT_REGISTRY_RECORDS = [
    {
        "birthRegistrationNumber": "20141000000000014",
        "fullNameEnglish": "Tanvir Hasan",
        "fullNameBangla": "\u09a4\u09be\u09a8\u09ad\u09c0\u09b0 \u09b9\u09be\u09b8\u09be\u09a8",
        "dateOfBirth": "2003-12-12",
        "gender": "male",
        "fatherName": "Md Abdul Haque Patwary",
        "motherName": "Kohinoor Kazmin",
    },
    {
        "birthRegistrationNumber": "20052692052156983",
        "fullNameEnglish": "Sharmin Noor",
        "fullNameBangla": "\u09b6\u09be\u09b0\u09ae\u09bf\u09a8 \u09a8\u09c1\u09b0",
        "dateOfBirth": "1991-04-01",
        "gender": "female",
        "fatherName": "Sabbir Islam",
        "motherName": "Mourmita Hossain",
    },
]


REGISTRY_FIELDS = [
    "birthRegistrationNumber",
    "fullNameEnglish",
    "fullNameBangla",
    "dateOfBirth",
    "gender",
    "fatherName",
    "motherName",
]


def _string(value: object) -> str:
    return unicodedata.normalize("NFC", normalize_whitespace(value))


def _normalize_record(record: dict[str, Any]) -> dict[str, str]:
    """Normalize registry data to the same keys used by API responses."""
    birth_number = normalize_birth_number(
        record.get("birthRegistrationNumber")
        or record.get("birthCertificateNumber")
        or record.get("birthRegNumber")
        or ""
    )

    return {
        "birthRegistrationNumber": birth_number,
        "fullNameEnglish": _string(
            record.get("fullNameEnglish") or record.get("full_name_english")
        ),
        "fullNameBangla": _string(
            record.get("fullNameBangla") or record.get("full_name_bangla")
        ),
        "dateOfBirth": normalize_date(
            record.get("dateOfBirth") or record.get("date_of_birth")
        ),
        "gender": _string(record.get("gender")).lower(),
        "fatherName": _string(record.get("fatherName") or record.get("father_name")),
        "motherName": _string(record.get("motherName") or record.get("mother_name")),
    }


def _registry_file_path(settings: object) -> str:
    return _string(getattr(settings, "birth_registry_data_file", ""))


def _load_records_from_file(path_value: str) -> list[dict[str, Any]]:
    """Load optional private registry records from a local JSON file."""
    if not path_value:
        return []

    path = Path(path_value)
    if not path.exists() or not path.is_file():
        return []

    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    if isinstance(parsed, dict):
        parsed = parsed.get("records", [])

    if not isinstance(parsed, list):
        return []

    return [item for item in parsed if isinstance(item, dict)]


@lru_cache(maxsize=8)
def _registry_index(path_value: str = "") -> dict[str, dict[str, str]]:
    """Index demo and optional private records by birth registration number."""
    records = [*DEFAULT_REGISTRY_RECORDS, *_load_records_from_file(path_value)]
    index: dict[str, dict[str, str]] = {}

    for record in records:
        normalized = _normalize_record(record)
        birth_number = normalized["birthRegistrationNumber"]
        if birth_number:
            index[birth_number] = normalized

    return index


def lookup_birth_registry_record(
    birth_registration_number: object,
    settings: object,
) -> dict[str, str] | None:
    """Return a normalized registry record for a birth registration number."""
    birth_number = normalize_birth_number(birth_registration_number)
    if not birth_number:
        return None

    return _registry_index(_registry_file_path(settings)).get(birth_number)
