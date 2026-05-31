from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables or .env."""

    ai_service_secret: str = Field(default="", alias="AI_SERVICE_SECRET")
    ocr_provider: str = Field(default="tesseract", alias="OCR_PROVIDER")
    mock_force_status: str = Field(default="passed", alias="MOCK_FORCE_STATUS")
    tesseract_cmd: str = Field(default="", alias="TESSERACT_CMD")
    tesseract_langs: str = Field(default="ben+eng", alias="TESSERACT_LANGS")
    max_image_mb: int = Field(default=8, alias="MAX_IMAGE_MB")
    min_ocr_confidence: float = Field(default=0.65, alias="MIN_OCR_CONFIDENCE")
    strict_matching: bool = Field(default=True, alias="STRICT_MATCHING")
    birth_registry_data_file: str = Field(default="", alias="BIRTH_REGISTRY_DATA_FILE")
    debug: bool = Field(default=False, alias="DEBUG")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def provider_name(self) -> str:
        """Fall back to Tesseract if an unsupported provider name is supplied."""
        provider = (self.ocr_provider or "tesseract").strip().lower()
        return provider if provider in {"tesseract", "mock"} else "tesseract"

    @property
    def max_image_bytes(self) -> int:
        """Expose upload size as bytes for request validation."""
        return max(1, int(self.max_image_mb or 8)) * 1024 * 1024

    @field_validator("debug", mode="before")
    @classmethod
    def parse_debug_flag(cls, value):
        if isinstance(value, bool):
            return value

        return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


@lru_cache
def get_settings() -> Settings:
    """Cache settings so request handlers share one parsed configuration."""
    return Settings()
