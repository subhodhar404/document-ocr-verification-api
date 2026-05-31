# Document OCR Verification API

![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688)
![Tests](https://img.shields.io/badge/tests-pytest-blue)

A FastAPI-based OCR and registry-backed document verification API for identity workflows, starting with Bangladesh birth certificate verification.

This service is designed as an independent OCR verification API that can integrate with backend identity systems. The first implemented verifier supports Bangladesh birth certificates, but the code structure is intentionally organized so additional document verifiers can be added later, such as NID cards, passports, certificates, licenses, and other registry-backed documents.

This project is not affiliated with, endorsed by, or connected to any government authority. Production use requires official registry access, legal authorization, privacy and security review, accuracy benchmarking, operational monitoring, and human review for uncertain cases.

## Overview

The API verifies an uploaded document image against submitted identity fields. For the current birth certificate verifier, OCR is used to read the birth registration number from the image. The service then looks up the corresponding registry or demo-registry record and compares the submitted fields against the registry values.

Current verification flow:

1. Upload a document image.
2. Run OCR on the image.
3. Extract the birth registration number for the current birth certificate verifier.
4. Look up the registry or demo registry record.
5. Compare submitted fields against registry fields.
6. Return a structured `passed`, `mismatch`, `not_found`, or `unreadable` response.

OCR is still required. Registry matching is used so verification does not depend on fragile full-field OCR extraction from every part of the document. The service uses Bangla-to-Bangla and English-to-English matching and does not use transliteration-based matching.

## Why Registry-Backed Verification?

Full OCR extraction can be brittle for real-world identity documents because images may be compressed, skewed, partially cropped, or printed with mixed scripts. Registry-backed verification keeps OCR focused on the strongest routing key for the current verifier: the birth registration number.

Once that number is read from the uploaded image, the service compares the submitted fields with trusted registry fields. This approach reduces dependence on noisy OCR output while still requiring the uploaded document image to contain the expected identifier.

## Key Features

- FastAPI service with JSON responses designed for backend integration.
- Tesseract OCR support with Bengali and English language configuration.
- Registry-backed verification for Bangladesh birth certificates.
- Strict field comparison for birth number, date of birth, gender, and names.
- Bangla-to-Bangla and English-to-English name matching.
- No transliteration-based matching.
- Shared-secret authentication through `X-AI-Service-Secret`.
- Configurable image size limit, OCR confidence threshold, and debug output.
- Demo registry support for local development and tests.
- Deterministic mock provider for controlled local integration testing.

## Supported Document Types

| Document type | Status | Notes |
| --- | --- | --- |
| Bangladesh birth certificate | Implemented | OCR extracts the birth registration number, then registry-backed matching verifies submitted fields. |
| NID cards | Planned/extensible | Can be added as a separate verifier with its own extraction and registry logic. |
| Passports | Planned/extensible | Requires authorized data source and document-specific validation. |
| Certificates and licenses | Planned/extensible | Suitable when an authoritative registry or issuer database is available. |
| Other registry-backed documents | Planned/extensible | Best fit when the document includes a stable lookup identifier. |

## Architecture

The service is intentionally small and integration-friendly:

- `app/main.py` exposes the FastAPI routes and keeps response shapes compatible with existing clients.
- `app/security.py` validates the internal service secret before request bodies are parsed.
- `app/ocr/` contains OCR providers. Tesseract is the production OCR provider; mock mode is for deterministic local testing.
- `app/verification/birth_certificate.py` coordinates image validation, OCR, birth number extraction, registry lookup, and response generation.
- `app/verification/registry.py` provides the demo registry and optional private registry-file loading.
- `app/verification/matcher.py` contains strict field comparison rules.
- `app/utils/image_io.py` decodes and preprocesses images before OCR.

The current implemented verifier is birth-certificate-specific, but the provider, registry, matcher, and verification modules are separated so other document types can be introduced without changing the existing API route names or response field names.

## Tech Stack

- Python 3.12
- FastAPI
- Uvicorn
- Pydantic Settings
- Pillow
- OpenCV
- pytesseract
- Tesseract OCR with Bengali language data
- pytest

## Project Structure

```text
document-ocr-service/
  app/
    main.py
    config.py
    security.py
    schemas.py
    ocr/
      base.py
      mock_provider.py
      tesseract_provider.py
    utils/
      image_io.py
    verification/
      birth_certificate.py
      matcher.py
      normalizer.py
      registry.py
  docs/
    API.md
    DEPLOYMENT.md
    SECURITY.md
  tests/
  .env.example
  Dockerfile
  requirements.txt
```

## API Endpoints

### `GET /health`

Returns service readiness, version, and selected OCR provider.

Example response:

```json
{
  "success": true,
  "service": "document-ocr-service",
  "version": "1.0.0",
  "provider": "tesseract",
  "ready": true
}
```

### `POST /v1/verify-birth-certificate`

Verifies a Bangladesh birth certificate image against submitted fields.

Required header:

```http
X-AI-Service-Secret: change-this-secret
```

The header name is part of the integration contract and should not be changed without coordinating all clients.

## Request Format

Content type: `multipart/form-data`

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `birth_certificate` | File | Yes | JPG, JPEG, PNG, or WebP image. PDF OCR is not enabled yet. |
| `claimed_fields` | JSON string | Yes | Submitted identity fields from the calling backend or workflow. |

Supported `claimed_fields` keys:

```json
{
  "birthRegistrationNumber": "20141000000000014",
  "birthCertificateNumber": "20141000000000014",
  "fullNameEnglish": "Tanvir Hasan",
  "fullNameBangla": "তানভীর হাসান",
  "fatherName": "Md Abdul Haque Patwary",
  "motherName": "Kohinoor Kazmin",
  "dateOfBirth": "2003-12-12",
  "gender": "male"
}
```

`birthRegistrationNumber` and `birthCertificateNumber` are normalized to the same current birth certificate identifier. Existing field names are preserved for backend compatibility.

## Response Examples

The response shape is intentionally stable for backend clients.

### Passed

```json
{
  "success": true,
  "status": "passed",
  "provider": "tesseract",
  "confidence": 0.913,
  "message": "Birth certificate information matched the registry record.",
  "rawTextPreview": "",
  "extractedFields": {
    "birthRegistrationNumber": "",
    "birthCertificateNumber": "",
    "fullNameEnglish": "",
    "fullNameBangla": "",
    "fatherName": "",
    "motherName": "",
    "dateOfBirth": "",
    "gender": ""
  },
  "fieldComparisons": [
    {
      "field": "birthRegistrationNumber",
      "submittedValue": "20141000000000014",
      "extractedValue": "",
      "matched": true,
      "confidence": 1.0,
      "note": ""
    }
  ],
  "failureReason": "",
  "extractionCandidates": {}
}
```

### Mismatch

```json
{
  "success": true,
  "status": "mismatch",
  "provider": "tesseract",
  "confidence": 0.901,
  "message": "Birth certificate information does not match submitted fields.",
  "rawTextPreview": "",
  "extractedFields": {
    "birthRegistrationNumber": "",
    "birthCertificateNumber": "",
    "fullNameEnglish": "",
    "fullNameBangla": "",
    "fatherName": "",
    "motherName": "",
    "dateOfBirth": "",
    "gender": ""
  },
  "fieldComparisons": [
    {
      "field": "fullNameEnglish",
      "submittedValue": "Wrong Name",
      "extractedValue": "",
      "matched": false,
      "confidence": 0.0,
      "note": "registry_mismatch"
    }
  ],
  "failureReason": "REGISTRY_MISMATCH",
  "extractionCandidates": {}
}
```

### Registry Not Found

```json
{
  "success": true,
  "status": "not_found",
  "provider": "tesseract",
  "confidence": 0.88,
  "message": "Birth registration record could not be found.",
  "rawTextPreview": "",
  "extractedFields": {
    "birthRegistrationNumber": "",
    "birthCertificateNumber": "",
    "fullNameEnglish": "",
    "fullNameBangla": "",
    "fatherName": "",
    "motherName": "",
    "dateOfBirth": "",
    "gender": ""
  },
  "fieldComparisons": [
    {
      "field": "birthRegistrationNumber",
      "submittedValue": "29991000000000099",
      "extractedValue": "",
      "matched": true,
      "confidence": 0.88,
      "note": ""
    }
  ],
  "failureReason": "REGISTRY_RECORD_NOT_FOUND",
  "extractionCandidates": {}
}
```

### OCR Unreadable / Critical Field Missing

```json
{
  "success": true,
  "status": "unreadable",
  "provider": "tesseract",
  "confidence": 0.42,
  "message": "Birth registration number could not be read. Please upload a clearer image.",
  "rawTextPreview": "",
  "extractedFields": {
    "birthRegistrationNumber": "",
    "birthCertificateNumber": "",
    "fullNameEnglish": "",
    "fullNameBangla": "",
    "fatherName": "",
    "motherName": "",
    "dateOfBirth": "",
    "gender": ""
  },
  "fieldComparisons": [],
  "failureReason": "CRITICAL_FIELD_MISSING",
  "extractionCandidates": {}
}
```

When `DEBUG=true`, `rawTextPreview`, `extractedFields`, and `extractionCandidates` may include diagnostic OCR data. Keep debug mode disabled in production unless the logs and responses are protected as sensitive data.

## Local Setup

```powershell
cd document-ocr-service
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Linux or macOS:

```bash
cd document-ocr-service
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Copy the example environment file and replace the shared secret:

```powershell
Copy-Item .env.example .env
```

## Tesseract Installation Notes

Tesseract must be installed separately for the `tesseract` provider.

Windows:

- Install Tesseract OCR.
- Install or include Bengali language data: `ben.traineddata`.
- If Tesseract is outside `PATH`, set `TESSERACT_CMD` to the executable path.

Ubuntu/Debian:

```bash
sudo apt-get update
sudo apt-get install tesseract-ocr tesseract-ocr-ben
```

Docker:

```powershell
docker build -t document-ocr-verification-api .
docker run --rm -p 8002:8002 --env-file .env document-ocr-verification-api
```

The included Dockerfile installs Tesseract and Bengali trained data.

## Environment Variables

The public `.env.example` uses placeholders only:

```env
AI_SERVICE_SECRET=change-this-secret
OCR_PROVIDER=tesseract
TESSERACT_CMD=
TESSERACT_LANGS=ben+eng
TESSDATA_PREFIX=
MAX_IMAGE_MB=8
MIN_OCR_CONFIDENCE=0.65
STRICT_MATCHING=true
DEBUG=false
```

| Variable | Description |
| --- | --- |
| `AI_SERVICE_SECRET` | Shared secret required in `X-AI-Service-Secret`. Use a strong private value outside source control. |
| `OCR_PROVIDER` | `tesseract` for OCR verification. `mock` exists for deterministic local integration tests. |
| `TESSERACT_CMD` | Optional path to the Tesseract executable. |
| `TESSERACT_LANGS` | Tesseract language list. Default is `ben+eng`. |
| `TESSDATA_PREFIX` | Optional path to the directory containing Tesseract language data. |
| `MAX_IMAGE_MB` | Maximum uploaded image size in megabytes. |
| `MIN_OCR_CONFIDENCE` | Minimum OCR confidence used by non-registry comparison paths. |
| `STRICT_MATCHING` | Preserved compatibility setting for strict matching behavior. |
| `DEBUG` | Enables diagnostic OCR output in responses. Keep `false` for production. |

The service also supports an optional private runtime setting, `BIRTH_REGISTRY_DATA_FILE`, for loading additional registry records from a JSON file. Do not commit private registry files.

## Run Command

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload
```

Health check:

```powershell
Invoke-RestMethod http://localhost:8002/health
```

## Example cURL Request

```bash
curl -X POST "http://localhost:8002/v1/verify-birth-certificate" \
  -H "X-AI-Service-Secret: change-this-secret" \
  -F "birth_certificate=@samples/public/birth-certificate.png;type=image/png" \
  -F 'claimed_fields={
    "birthRegistrationNumber":"20141000000000014",
    "fullNameEnglish":"Tanvir Hasan",
    "fullNameBangla":"তানভীর হাসান",
    "fatherName":"Md Abdul Haque Patwary",
    "motherName":"Kohinoor Kazmin",
    "dateOfBirth":"2003-12-12",
    "gender":"male"
  }'
```

Use only public or synthetic sample images in a public repository.

## Testing

```powershell
python -m compileall app
python -m pytest
```

The test suite uses deterministic paths and mocked OCR where appropriate. A local Tesseract installation is required for live OCR use, but the included unit tests should not require a real Tesseract binary.

## Integration With Backend Systems

This service is intended to run behind a backend API, not as a public browser-facing endpoint. A typical integration stores the same shared secret in the backend and sends OCR verification requests over an internal network.

Example backend environment:

```env
DOCUMENT_OCR_ENABLED=true
DOCUMENT_OCR_SERVICE_URL=http://localhost:8002
DOCUMENT_OCR_SERVICE_SECRET=same_value_as_AI_SERVICE_SECRET
DOCUMENT_OCR_TIMEOUT_MS=10000
```

Keep these integration contracts stable unless all clients are updated together:

- Route: `POST /v1/verify-birth-certificate`
- Header: `X-AI-Service-Secret`
- File field: `birth_certificate`
- Form field: `claimed_fields`
- Response fields: `status`, `provider`, `confidence`, `message`, `rawTextPreview`, `extractedFields`, `fieldComparisons`, `failureReason`

## Security Notes

- Do not commit `.env`, private registry files, uploaded citizen documents, or private samples.
- Use a strong `AI_SERVICE_SECRET` and rotate it if exposed.
- Run the service on a private network behind the main backend.
- Keep `DEBUG=false` for production because debug responses may expose OCR text and document-derived values.
- Apply rate limits, request size limits, access logs, and monitoring at the gateway or backend layer.
- Treat uploaded images, OCR output, and registry records as sensitive personal data.
- Use official registry access only with legal authorization and clear retention policies.

More notes are available in [docs/SECURITY.md](docs/SECURITY.md).

## Limitations

- The implemented verifier currently supports Bangladesh birth certificate images only.
- PDF OCR is not enabled.
- OCR accuracy depends on image quality, scan quality, language data, and Tesseract configuration.
- Demo registry records are for local development and tests only.
- This service does not prove government authenticity without authorized registry access.
- Automated results should be paired with human review for high-risk or uncertain cases.

## Roadmap

- Add document-specific verifier interfaces for additional registry-backed document types.
- Add a production registry adapter behind a secure authorization boundary.
- Add structured audit events without storing raw documents by default.
- Add benchmark datasets using synthetic or legally cleared samples.
- Add CI for linting, tests, and container builds.
- Add optional PDF-to-image preprocessing if production requirements justify it.

## Disclaimer

This project is a software engineering portfolio and integration component. It is not an official government service and does not provide legal identity verification by itself. Production deployment requires official registry access, legal authorization, data protection review, security assessment, accuracy benchmarking, and human oversight.

## License

No license file is currently included in this folder. Add a clear `LICENSE` file before publishing or accepting external reuse.
