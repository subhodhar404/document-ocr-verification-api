from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class OcrReadResult:
    provider: str
    raw_text: str = ""
    confidence: float = 0.0
    failure_reason: str = ""
    message: str = ""


class OcrProvider(Protocol):
    provider_name: str

    def extract_text(self, file_bytes: bytes, content_type: str) -> OcrReadResult:
        ...

