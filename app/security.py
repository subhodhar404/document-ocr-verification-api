import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from .config import Settings, get_settings


def _error(status_value: str, message: str, failure_reason: str) -> dict:
    """Build an integration-compatible error payload."""
    return {
        "success": False,
        "status": status_value,
        "provider": "",
        "confidence": 0.0,
        "message": message,
        "rawTextPreview": "",
        "extractedFields": {
            "birthRegistrationNumber": "",
            "birthCertificateNumber": "",
            "fullNameEnglish": "",
            "fullNameBangla": "",
            "fatherName": "",
            "motherName": "",
            "dateOfBirth": "",
            "gender": "",
        },
        "fieldComparisons": [],
        "failureReason": failure_reason,
    }


def validate_ai_service_secret_value(
    x_ai_service_secret: str | None,
    settings: Settings,
) -> tuple[int, dict] | None:
    """Validate the internal shared secret without reading the request body."""
    configured_secret = settings.ai_service_secret.strip()

    if not configured_secret:
        return (
            status.HTTP_503_SERVICE_UNAVAILABLE,
            _error(
                "failed",
                "Document OCR service secret is not configured.",
                "service_secret_not_configured",
            ),
        )

    if not x_ai_service_secret:
        return (
            status.HTTP_401_UNAUTHORIZED,
            _error(
                "failed",
                "Missing OCR service authorization.",
                "missing_service_secret",
            ),
        )

    # Constant-time comparison avoids leaking useful timing information.
    if not secrets.compare_digest(x_ai_service_secret, configured_secret):
        return (
            status.HTTP_403_FORBIDDEN,
            _error(
                "failed",
                "Invalid OCR service authorization.",
                "invalid_service_secret",
            ),
        )

    return None


def require_ai_service_secret(
    x_ai_service_secret: Annotated[
        str | None, Header(alias="X-AI-Service-Secret")
    ] = None,
    settings: Settings = Depends(get_settings),
) -> None:
    """FastAPI dependency used by protected OCR verification routes."""
    validation_error = validate_ai_service_secret_value(
        x_ai_service_secret,
        settings,
    )

    if validation_error:
        status_code, payload = validation_error
        raise HTTPException(status_code=status_code, detail=payload)
