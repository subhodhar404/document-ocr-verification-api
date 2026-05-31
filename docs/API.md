# API Reference

This service keeps a small, stable API surface for backend integration.

## Health

`GET /health`

Returns service status, version, selected provider, and readiness.

## Birth Certificate Verification

`POST /v1/verify-birth-certificate`

Required header:

```http
X-AI-Service-Secret: <shared-secret>
```

Multipart fields:

| Field | Type | Description |
| --- | --- | --- |
| `birth_certificate` | File | JPG, JPEG, PNG, or WebP document image. |
| `claimed_fields` | JSON string | Submitted fields to compare against the registry record. |

The route name, header name, form field names, and response field names are integration contracts with existing backend clients.

## Status Values

| Status | Meaning |
| --- | --- |
| `passed` | OCR found the document identifier and submitted fields matched the registry record. |
| `mismatch` | OCR or registry-backed comparison found a field mismatch. |
| `not_found` | OCR found the document identifier, but no registry record was found. |
| `unreadable` | OCR could not read the document image or critical identifier. |
| `low_confidence` | OCR-based comparison did not meet the configured confidence threshold. |
| `failed` | Service configuration, provider, or request validation failed. |

## Debug Output

When `DEBUG=true`, responses may include OCR text, extracted fields, and extraction candidates. Keep debug disabled in production.
