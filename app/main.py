import json

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from .config import Settings, get_settings
from .schemas import model_to_dict
from .security import require_ai_service_secret, validate_ai_service_secret_value
from .verification.birth_certificate import (
    empty_failed_response,
    verify_birth_certificate_bytes,
)

SERVICE_VERSION = "1.0.0"

app = FastAPI(
    title="Document OCR Verification API",
    version=SERVICE_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.middleware("http")
async def enforce_service_secret_before_body_parse(request: Request, call_next):
    """Reject unauthorized verification requests before FastAPI reads uploads."""
    if (
        request.method.upper() == "POST"
        and request.url.path == "/v1/verify-birth-certificate"
    ):
        validation_error = validate_ai_service_secret_value(
            request.headers.get("X-AI-Service-Secret"),
            get_settings(),
        )
        if validation_error:
            status_code, payload = validation_error
            return JSONResponse(status_code=status_code, content=payload)

    return await call_next(request)


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException):
    """Keep error responses in the same shape expected by backend clients."""
    if isinstance(exc.detail, dict):
        return JSONResponse(status_code=exc.status_code, content=exc.detail)

    return JSONResponse(
        status_code=exc.status_code,
        content=model_to_dict(
            empty_failed_response(
                provider="",
                message=str(exc.detail),
                failure_reason="http_error",
            )
        ),
    )


@app.get("/health")
async def health(settings: Settings = Depends(get_settings)):
    """Return lightweight service readiness data for orchestration checks."""
    return {
        "success": True,
        "service": "document-ocr-service",
        "version": SERVICE_VERSION,
        "provider": settings.provider_name,
        "ready": True,
    }


@app.post("/v1/verify-birth-certificate")
async def verify_birth_certificate(
    _: None = Depends(require_ai_service_secret),
    birth_certificate: UploadFile = File(...),
    claimed_fields: str = Form(...),
    settings: Settings = Depends(get_settings),
):
    """Verify one uploaded birth certificate image against submitted fields."""
    try:
        parsed_claimed_fields = json.loads(claimed_fields or "{}")
    except json.JSONDecodeError:
        response = empty_failed_response(
            provider=settings.provider_name,
            message="claimed_fields must be a valid JSON object.",
            failure_reason="invalid_claimed_fields",
        )
        return JSONResponse(status_code=400, content=model_to_dict(response))

    if not isinstance(parsed_claimed_fields, dict):
        response = empty_failed_response(
            provider=settings.provider_name,
            message="claimed_fields must be a JSON object.",
            failure_reason="invalid_claimed_fields",
        )
        return JSONResponse(status_code=400, content=model_to_dict(response))

    file_bytes = await birth_certificate.read()
    response = verify_birth_certificate_bytes(
        file_bytes=file_bytes,
        content_type=birth_certificate.content_type or "",
        filename=birth_certificate.filename or "",
        claimed_fields=parsed_claimed_fields,
        settings=settings,
    )

    return JSONResponse(status_code=200, content=model_to_dict(response))
