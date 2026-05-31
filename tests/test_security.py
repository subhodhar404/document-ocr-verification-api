import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


def _client(monkeypatch):
    monkeypatch.setenv("AI_SERVICE_SECRET", "test-secret")
    monkeypatch.setenv("OCR_PROVIDER", "mock")
    monkeypatch.setenv("MOCK_FORCE_STATUS", "passed")
    get_settings.cache_clear()
    return TestClient(app)


def test_missing_secret_returns_401(monkeypatch):
    client = _client(monkeypatch)

    response = client.post("/v1/verify-birth-certificate")

    assert response.status_code == 401
    assert response.json()["failureReason"] == "missing_service_secret"


def test_invalid_secret_returns_403(monkeypatch):
    client = _client(monkeypatch)

    response = client.post(
        "/v1/verify-birth-certificate",
        headers={"X-AI-Service-Secret": "bad-secret"},
    )

    assert response.status_code == 403
    assert response.json()["failureReason"] == "invalid_service_secret"


def test_mock_provider_passed_response_shape(monkeypatch):
    client = _client(monkeypatch)
    claimed_fields = {
        "birthRegistrationNumber": "20001234567890123",
        "fullNameEnglish": "Rahim Uddin",
        "fatherName": "Karim Uddin",
        "motherName": "Amena Begum",
        "dateOfBirth": "2001-07-05",
        "gender": "male",
    }

    response = client.post(
        "/v1/verify-birth-certificate",
        headers={"X-AI-Service-Secret": "test-secret"},
        data={"claimed_fields": __import__("json").dumps(claimed_fields)},
        files={"birth_certificate": ("birth.png", b"mock image", "image/png")},
    )

    payload = response.json()

    assert response.status_code == 200
    assert payload["success"] is True
    assert payload["status"] == "passed"
    assert payload["provider"] == "mock"
    assert "verification" not in payload
    assert payload["rawTextPreview"] == ""
    assert payload["extractedFields"]["birthRegistrationNumber"] == ""
    assert isinstance(payload["fieldComparisons"], list)
