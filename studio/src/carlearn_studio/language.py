"""Language selection from explicit Microsoft Learn locale segments."""

import re
from urllib.parse import urlsplit


def detect_language(url: str) -> str | None:
    try:
        path = urlsplit(url).path
    except ValueError:
        return None
    locale = re.match(r"^/([a-z]{2,3})-([a-z]{2}|[0-9]{3})(?:/|$)", path, re.IGNORECASE)
    return locale[1].lower() if locale else None


def validate_language(language: str) -> str:
    language = language.lower()
    if language not in {"de", "en"}:
        raise ValueError(f"Unsupported speech language: {language}; supported: de, en")
    return language
