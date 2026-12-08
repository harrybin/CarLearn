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


SOURCE_DEFAULT_LANGUAGE = "en"


def default_course_language(url: str) -> str:
    """Course language of the source page: its locale segment, else Learn's default locale (en-us)."""
    detected = detect_language(url)
    return detected if detected in {"de", "en"} else SOURCE_DEFAULT_LANGUAGE


def validate_language(language: str) -> str:
    language = language.lower()
    if language not in {"de", "en"}:
        raise ValueError(f"Unsupported speech language: {language}; supported: de, en")
    return language


VOICES = ("female", "male")


def validate_voice(voice: str | None) -> str | None:
    """Narrator gender; `None` or "" keeps the course language's default voice."""
    if voice is None or voice == "":
        return None
    if not isinstance(voice, str) or voice.lower() not in VOICES:
        raise ValueError(f"Unsupported voice: {voice}; supported: female, male")
    return voice.lower()
