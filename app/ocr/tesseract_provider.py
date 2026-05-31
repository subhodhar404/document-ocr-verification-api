from __future__ import annotations

from app.config import Settings
from app.ocr.base import OcrReadResult
from app.utils.image_io import decode_image, preprocess_for_ocr


class TesseractProvider:
    """OCR provider backed by the local Tesseract binary."""

    provider_name = "tesseract"

    def __init__(self, settings: Settings):
        self.settings = settings

    def _configure_tesseract(self):
        """Configure pytesseract and confirm the requested language data exists."""
        try:
            import pytesseract
        except Exception as exc:  # pragma: no cover - depends on environment
            return None, f"pytesseract_import_failed:{exc.__class__.__name__}"

        if self.settings.tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = self.settings.tesseract_cmd

        try:
            pytesseract.get_tesseract_version()
        except Exception:  # pragma: no cover - depends on installed binary
            return None, "provider_unavailable"

        try:
            available_languages = set(pytesseract.get_languages(config=""))
        except Exception:
            available_languages = set()

        requested_languages = {
            item.strip()
            for item in self.settings.tesseract_langs.split("+")
            if item.strip()
        }

        # Bengali traineddata is required for the current birth certificate flow.
        if "ben" in requested_languages and available_languages and "ben" not in available_languages:
            return None, "provider_unavailable"

        return pytesseract, ""

    def extract_text(self, file_bytes: bytes, content_type: str) -> OcrReadResult:
        """Decode, preprocess, and OCR an uploaded document image."""
        image = decode_image(file_bytes)
        if image is None:
            return OcrReadResult(
                provider=self.provider_name,
                raw_text="",
                confidence=0.0,
                failure_reason="unreadable_image",
                message="The document image could not be decoded.",
            )

        pytesseract, failure_reason = self._configure_tesseract()
        if pytesseract is None:
            return OcrReadResult(
                provider=self.provider_name,
                raw_text="",
                confidence=0.0,
                failure_reason=failure_reason or "provider_unavailable",
                message=(
                    "Tesseract OCR is not available or Bengali traineddata is missing."
                ),
            )

        from pytesseract import Output

        best_text = ""
        best_confidence = 0.0

        # Try several conservative preprocessing variants and keep the strongest read.
        for candidate in preprocess_for_ocr(image):
            try:
                data = pytesseract.image_to_data(
                    candidate,
                    lang=self.settings.tesseract_langs,
                    output_type=Output.DICT,
                )
                text = pytesseract.image_to_string(
                    candidate,
                    lang=self.settings.tesseract_langs,
                )
            except Exception:
                continue

            confidences = []
            for raw_confidence in data.get("conf", []):
                try:
                    confidence = float(raw_confidence)
                except (TypeError, ValueError):
                    continue
                if confidence >= 0:
                    confidences.append(confidence / 100.0)

            average_confidence = (
                sum(confidences) / len(confidences) if confidences else 0.0
            )
            normalized_text = (text or "").strip()

            if (
                average_confidence > best_confidence
                or len(normalized_text) > len(best_text)
            ):
                best_text = normalized_text
                best_confidence = average_confidence

        return OcrReadResult(
            provider=self.provider_name,
            raw_text=best_text,
            confidence=max(0.0, min(1.0, best_confidence)),
            failure_reason="",
            message="",
        )
