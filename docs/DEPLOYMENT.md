# Deployment Notes

This service is designed to run independently from the main backend/frontend stack while preserving a stable internal API contract.

## Runtime

- Python 3.12
- Tesseract OCR
- Bengali trained data (`ben.traineddata`)
- Environment variables from `.env` or the deployment platform

## Docker

```bash
docker build -t document-ocr-verification-api .
docker run --rm -p 8002:8002 --env-file .env document-ocr-verification-api
```

The Dockerfile installs Tesseract and Bengali language data.

## Production Checklist

- Set a strong `AI_SERVICE_SECRET`.
- Keep `OCR_PROVIDER=tesseract`.
- Keep `DEBUG=false`.
- Confirm Tesseract can load `ben+eng`.
- Place the service behind the backend or private gateway.
- Configure request limits, rate limits, health checks, and monitoring.
- Use authorized registry access and private registry files only outside source control.
- Benchmark OCR and verification behavior on legally cleared samples before relying on automated decisions.
