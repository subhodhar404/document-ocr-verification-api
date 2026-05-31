from typing import Any, Literal

from pydantic import BaseModel, Field


VerificationStatus = Literal[
    "passed", "mismatch", "not_found", "unreadable", "low_confidence", "failed"
]


class ExtractedFields(BaseModel):
    """Document fields exposed in the stable verification response shape."""

    birthRegistrationNumber: str = ""
    birthCertificateNumber: str = ""
    fullNameEnglish: str = ""
    fullNameBangla: str = ""
    fatherName: str = ""
    motherName: str = ""
    dateOfBirth: str = ""
    gender: str = ""


class FieldComparison(BaseModel):
    """Comparison result for one submitted field."""

    field: str
    submittedValue: str = ""
    extractedValue: str = ""
    matched: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    note: str = ""


class VerificationResponse(BaseModel):
    """Top-level API response returned by verification endpoints."""

    success: bool = True
    status: VerificationStatus
    provider: str
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    message: str
    rawTextPreview: str = ""
    extractedFields: ExtractedFields = Field(default_factory=ExtractedFields)
    fieldComparisons: list[FieldComparison] = Field(default_factory=list)
    failureReason: str = ""
    extractionCandidates: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)


def model_to_dict(model: BaseModel) -> dict:
    """Support both Pydantic v1 and v2 serialization APIs."""
    if hasattr(model, "model_dump"):
        return model.model_dump()

    return model.dict()
