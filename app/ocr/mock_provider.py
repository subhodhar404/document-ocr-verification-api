from app.schemas import ExtractedFields
from app.verification.normalizer import normalize_date, normalize_birth_number


def _string(value: object) -> str:
    return "" if value is None else str(value).strip()


class MockProvider:
    """Deterministic provider used only for local integration tests."""

    provider_name = "mock"

    def __init__(self, force_status: str = "passed"):
        self.force_status = (force_status or "passed").strip().lower()

    def build_extracted_fields(self, claimed_fields: dict) -> ExtractedFields:
        """Return predictable extracted fields for the configured mock status."""
        birth_number = normalize_birth_number(
            claimed_fields.get("birthRegistrationNumber")
            or claimed_fields.get("birthCertificateNumber")
            or ""
        )

        fields = ExtractedFields(
            birthRegistrationNumber=birth_number,
            birthCertificateNumber=birth_number,
            fullNameEnglish=_string(claimed_fields.get("fullNameEnglish")),
            fullNameBangla=_string(claimed_fields.get("fullNameBangla")),
            fatherName=_string(claimed_fields.get("fatherName")),
            motherName=_string(claimed_fields.get("motherName")),
            dateOfBirth=normalize_date(claimed_fields.get("dateOfBirth") or ""),
            gender=_string(claimed_fields.get("gender")).lower(),
        )

        if self.force_status == "mismatch":
            fields.dateOfBirth = (
                "1900-01-01"
                if fields.dateOfBirth != "1900-01-01"
                else "1900-01-02"
            )

        if self.force_status in {"unreadable", "failed"}:
            return ExtractedFields()

        if self.force_status == "low_confidence":
            return ExtractedFields(
                birthRegistrationNumber=fields.birthRegistrationNumber,
                birthCertificateNumber=fields.birthCertificateNumber,
            )

        return fields

    def build_raw_text(self, fields: ExtractedFields) -> str:
        """Build synthetic OCR text from mocked extracted fields."""
        return "\n".join(
            value
            for value in [
                f"Birth Registration Number: {fields.birthRegistrationNumber}",
                f"Name: {fields.fullNameEnglish}",
                f"নাম: {fields.fullNameBangla}",
                f"Father: {fields.fatherName}",
                f"Mother: {fields.motherName}",
                f"Date of Birth: {fields.dateOfBirth}",
                f"Gender: {fields.gender}",
            ]
            if value.split(":", 1)[-1].strip()
        )
