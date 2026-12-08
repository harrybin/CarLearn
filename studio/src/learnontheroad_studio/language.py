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


NARRATORS = ("male", "female")


def default_narrator(language: str) -> str:
    """Voice used before narrator choice existed: Thorsten (male) for de, Lessac (female) for en."""
    return "male" if language.lower().startswith("de") else "female"


def validate_narrator(narrator: str | None) -> str | None:
    """`None` or "" means the language default; otherwise "male" or "female"."""
    if narrator is None or narrator == "":
        return None
    if not isinstance(narrator, str) or narrator.lower() not in NARRATORS:
        raise ValueError("Narrator voice must be male or female")
    return narrator.lower()


def validate_language(language: str) -> str:
    language = language.lower()
    if language not in {"de", "en"}:
        raise ValueError(f"Unsupported speech language: {language}; supported: de, en")
    return language
