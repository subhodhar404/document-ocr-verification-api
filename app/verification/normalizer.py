import re
import unicodedata


_DIGIT_MAP = str.maketrans(
    {
        "০": "0",
        "১": "1",
        "২": "2",
        "৩": "3",
        "৪": "4",
        "৫": "5",
        "৬": "6",
        "৭": "7",
        "৮": "8",
        "৯": "9",
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
        "۰": "0",
        "۱": "1",
        "۲": "2",
        "۳": "3",
        "۴": "4",
        "۵": "5",
        "۶": "6",
        "۷": "7",
        "۸": "8",
        "۹": "9",
    }
)


def normalize_digits(value: object) -> str:
    return str(value or "").translate(_DIGIT_MAP)


def normalize_whitespace(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\u00a0", " ")).strip()


def _normalize_punctuation(value: str) -> str:
    value = value.replace("\u200c", "").replace("\u200d", "")
    return re.sub(r"[\-–—_:;,.।|/\\()[\]{}\"'`~!@#$%^&*+=<>?]+", " ", value)


def normalize_english_text(value: object) -> str:
    normalized = normalize_digits(value)
    normalized = unicodedata.normalize("NFKC", normalized)
    normalized = _normalize_punctuation(normalized)
    normalized = normalize_whitespace(normalized).lower()
    return normalized


def normalize_bangla_text(value: object) -> str:
    normalized = normalize_digits(value)
    normalized = unicodedata.normalize("NFC", normalized)
    normalized = _normalize_punctuation(normalized)
    return normalize_whitespace(normalized)


def normalize_birth_number(value: object) -> str:
    return re.sub(r"\D+", "", normalize_digits(value))


def normalize_date(value: object) -> str:
    raw_value = normalize_whitespace(normalize_digits(value))
    if not raw_value:
        return ""

    compact = raw_value.replace("/", "-").replace(".", "-").replace("\\", "-")
    compact = re.sub(r"\s+", "", compact)

    ymd_match = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", compact)
    if ymd_match:
        year, month, day = ymd_match.groups()
        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"

    dmy_match = re.match(r"^(\d{1,2})-(\d{1,2})-(\d{4})$", compact)
    if dmy_match:
        day, month, year = dmy_match.groups()
        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"

    digits_only = re.sub(r"\D+", "", compact)
    if len(digits_only) == 8:
        if digits_only[:4].isdigit() and 1900 <= int(digits_only[:4]) <= 2100:
            return f"{digits_only[:4]}-{digits_only[4:6]}-{digits_only[6:8]}"

        return f"{digits_only[4:8]}-{digits_only[2:4]}-{digits_only[0:2]}"

    return compact

