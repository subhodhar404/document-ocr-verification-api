# Document OCR Verification API

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688)
![Tests](https://img.shields.io/badge/tests-pytest-blue)
![License](https://img.shields.io/badge/license-CC0--1.0-lightgrey)

A FastAPI-based OCR and registry-backed document verification API for identity workflows, starting with Bangladesh birth certificate verification.

This service is designed as an independent OCR verification microservice that can integrate with backend identity systems. The first implemented verifier supports Bangladesh birth certificates, while the code structure is organized so additional registry-backed document verifiers can be added later, such as NID cards, passports, certificates, licenses, and other identity documents.

> This project is not affiliated with, endorsed by, or connected to any government authority. Production use requires official registry access, legal authorization, privacy and security review, accuracy benchmarking, monitoring, and human review for uncertain cases.

---

## What It Does

The API verifies an uploaded document image against submitted identity fields.

For the current birth certificate verifier, OCR is used to extract the birth registration number from the uploaded certificate image. The service then looks up the corresponding registry or demo-registry record and compares the submitted fields against trusted registry values.

Current verification flow:

```text
Document image
    ↓
OCR processing
    ↓
Birth registration number extraction
    ↓
Registry lookup
    ↓
Strict field matching
    ↓
Structured verification response
```

OCR is still required. Registry-backed matching is used so verification does not depend on fragile full-field OCR extraction from every part of a complex document image.

---

## Why Registry-Backed Verification?

Real-world identity documents often contain mixed Bangla/English text, stamps, seals, QR codes, watermarks, multi-column layouts, and noisy scans. Full OCR extraction of every identity field can be brittle.

This service keeps OCR focused on the strongest routing key for the current verifier: the birth registration number. Once the number is read from the uploaded document, submitted identity fields are compared against the registry record.

This design is more reliable than OCR-only verification while still requiring the uploaded document image to contain the expected identifier.

---

## Key Features

* FastAPI-based OCR verification API
* Tesseract OCR support
* Bengali and English OCR configuration
* Registry-backed birth certificate verification
* Strict field matching against registry records
* Bangla-to-Bangla and English-to-English comparison
* No transliteration-based matching
* Shared-secret authentication using `X-AI-Service-Secret`
* Configurable image size, OCR provider, and debug behavior
* Mock provider for deterministic local integration tests
* Test coverage for matching and security logic
* Docker-ready service structure

---

## Supported Document Types

| Document type                   | Status               | Notes                                                                                                |
| ------------------------------- | -------------------- | ---------------------------------------------------------------------------------------------------- |
| Bangladesh birth certificate    | Implemented          | OCR extracts the birth registration number, then registry-backed matching verifies submitted fields. |
| NID cards                       | Planned / extensible | Can be added as a separate verifier with its own extraction and registry logic.                      |
| Passports                       | Planned / extensible | Requires authorized data source and document-specific validation.                                    |
| Certificates and licenses       | Planned / extensible | Suitable when an authoritative registry or issuer database exists.                                   |
| Other registry-backed documents | Planned / extensible | Best fit when the document includes a stable lookup identifier.                                      |

---

## Tech Stack

* Python 3.11+
* FastAPI
* Uvicorn
* Pydantic Settings
* Pillow
* OpenCV
* pytesseract
* Tesseract OCR with Bengali language data
* pytest

---

## Project Structure

```text
document-ocr-verification-api/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── security.py
│   ├── schemas.py
│   ├── ocr/
│   │   ├── base.py
│   │   ├── mock_provider.py
│   │   └── tesseract_provider.py
│   ├── utils/
│   │   └── image_io.py
│   └── verification/
│       ├── birth_certificate.py
│       ├── matcher.py
│       ├── normalizer.py
│       └── registry.py
├── docs/
│   ├── API.md
│   ├── DEPLOYMENT.md
│   └── SECURITY.md
├── tests/
├── .env.example
├── Dockerfile
├── requirements.txt
└── README.md
```

---

## API Overview

### Health Check

```http
GET /health
```

Returns service readiness, version, and selected OCR provider.

### Verify Birth Certificate

```http
POST /v1/verify-birth-certificate
```

Required header:

```http
X-AI-Service-Secret: <shared-secret>
```

Multipart fields:

| Field               | Type        | Required | Description                                        |
| ------------------- | ----------- | -------- | -------------------------------------------------- |
| `birth_certificate` | File        | Yes      | JPG, JPEG, PNG, or WebP document image             |
| `claimed_fields`    | JSON string | Yes      | Submitted identity fields from the calling backend |

Example `claimed_fields`:

```json
{
  "birthRegistrationNumber": "20141000000000014",
  "fullNameEnglish": "Tanvir Hasan",
  "fullNameBangla": "তানভীর হাসান",
  "fatherName": "Md Abdul Haque Patwary",
  "motherName": "Kohinoor Kazmin",
  "dateOfBirth": "2003-12-12",
  "gender": "male"
}
```

Possible verification statuses:

| Status           | Meaning                                                                            |
| ---------------- | ---------------------------------------------------------------------------------- |
| `passed`         | OCR found the document identifier and submitted fields matched the registry record |
| `mismatch`       | OCR or registry-backed comparison found a field mismatch                           |
| `not_found`      | OCR found the identifier, but no registry record was found                         |
| `unreadable`     | OCR could not read the document image or critical identifier                       |
| `low_confidence` | OCR confidence did not meet the configured threshold                               |
| `failed`         | Provider, configuration, or request validation failed                              |

Full API examples are available in [docs/API.md](docs/API.md).

---

## Quick Start

### 1. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure environment

Copy `.env.example` to `.env` and set your local values.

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

Do not commit `.env`.

### 4. Install Tesseract OCR

Tesseract must be installed separately for the `tesseract` provider.

Windows users should install Tesseract OCR and make sure Bengali language data is available.

Check available languages:

```bash
tesseract --list-langs
```

Expected languages include:

```text
ben
eng
osd
```

Ubuntu/Debian:

```bash
sudo apt-get update
sudo apt-get install tesseract-ocr tesseract-ocr-ben
```

### 5. Run the API

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload
```

Open:

```text
http://localhost:8002/health
```

---

## Docker

```bash
docker build -t document-ocr-verification-api .
docker run --rm -p 8002:8002 --env-file .env document-ocr-verification-api
```

The included Dockerfile installs Tesseract and Bengali trained data.

---

## Testing

```bash
python -m compileall app
python -m pytest
```

The test suite uses deterministic paths and mocked OCR where appropriate. A local Tesseract installation is required for live OCR use, but the unit tests should not require a real Tesseract binary.

---

## Backend Integration

This service is intended to run behind a trusted backend, not as a public browser-facing endpoint.

Example backend environment:

```env
DOCUMENT_OCR_ENABLED=true
DOCUMENT_OCR_SERVICE_URL=http://localhost:8002
DOCUMENT_OCR_SERVICE_SECRET=same_value_as_AI_SERVICE_SECRET
DOCUMENT_OCR_TIMEOUT_MS=30000
```

Keep these integration contracts stable unless all clients are updated together:

* Route: `POST /v1/verify-birth-certificate`
* Header: `X-AI-Service-Secret`
* File field: `birth_certificate`
* Form field: `claimed_fields`
* Response fields: `status`, `provider`, `confidence`, `message`, `rawTextPreview`, `extractedFields`, `fieldComparisons`, `failureReason`

---

## Documentation

* [API Reference](docs/API.md)
* [Deployment Notes](docs/DEPLOYMENT.md)
* [Security Notes](docs/SECURITY.md)

---

## Security Notes

* Do not commit `.env`, uploaded documents, private samples, or registry exports.
* Keep `AI_SERVICE_SECRET` private and rotate it if exposed.
* Keep `DEBUG=false` in production.
* Run the service behind a backend or private gateway.
* Treat uploaded images, OCR output, and registry records as sensitive personal data.
* Use official registry access only with legal authorization.
* Add human review for mismatches, unreadable documents, and high-risk decisions.

More details are available in [docs/SECURITY.md](docs/SECURITY.md).

---

## Limitations

* The implemented verifier currently supports Bangladesh birth certificate images.
* PDF OCR is not enabled yet.
* OCR accuracy depends on image quality, scan quality, language data, and Tesseract configuration.
* Demo registry records are for local development and tests only.
* This service does not prove official document authenticity without authorized registry access.
* Automated decisions should be paired with human review in production workflows.

---

## Roadmap

* Add a verifier interface for additional document types
* Add production registry adapter support
* Add QR/barcode verification
* Add optional PDF-to-image preprocessing
* Add template-aware region extraction
* Add structured audit events
* Add CI for tests and container builds
* Add benchmarking with synthetic or legally cleared samples

---

## Disclaimer

This project is a software engineering portfolio and integration component. It is not an official government service and does not provide legal identity verification by itself.

Production deployment requires official registry access, legal authorization, data protection review, security assessment, accuracy benchmarking, monitoring, and human oversight.

---

## License

This project is released under the CC0 1.0 Universal license. See the [LICENSE](LICENSE) file for details.
