"""Language resolution: explicit choice > Microsoft Learn locale in the URL > ask the user."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .i18n import DEFAULT_UI_LANGUAGE, LocalizedError, t

COURSE_LANGUAGES: tuple[str, ...] = ("de", "en")
# Narrator voices; mirrors learnontheroad_studio.language.NARRATORS/default_narrator.
VOICES: tuple[str, ...] = ("male", "female")
_DEFAULT_VOICES: dict[str, str] = {"de": "male", "en": "female"}
# German defaults kept for backward compatibility.
SUPPORTED_LANGUAGES: dict[str, str] = {
    code: t(f"language.name.{code}", DEFAULT_UI_LANGUAGE) for code in COURSE_LANGUAGES
}
ASK_LANGUAGE_MESSAGE = t("language.ask", DEFAULT_UI_LANGUAGE)

_ALIASES: dict[str, str] = {
    "de": "de",
    "deu": "de",
    "ger": "de",
    "german": "de",
    "deutsch": "de",
    "en": "en",
    "eng": "en",
    "english": "en",
    "englisch": "en",
}

# Mirrors learnontheroad_studio.language.detect_language (Studio is not importable in Hermes' venv).
_LOCALE = re.compile(r"^/([a-z]{2,3})-([a-z]{2}|[0-9]{3})(?:/|$)", re.IGNORECASE)


class LanguageError(LocalizedError, ValueError):
    """The language is missing or unsupported."""


def default_voice(language: str) -> str:
    """The original voice of a course language (de: male Thorsten, en: female Lessac)."""
    return _DEFAULT_VOICES.get(language[:2].lower(), "female")


def language_names(ui_language: str = DEFAULT_UI_LANGUAGE) -> dict[str, str]:
    """Supported course languages with display names in ``ui_language``."""
    return {code: t(f"language.name.{code}", ui_language) for code in COURSE_LANGUAGES}


def detect_language(url: str) -> str | None:
    try:
        path = urlsplit(url).path
    except ValueError:
        return None
    match = _LOCALE.match(path)
    return match[1].lower() if match else None


def normalize_language(value: str) -> str:
    key = value.strip().lower().replace("_", "-")
    code = _ALIASES.get(key) or _ALIASES.get(key.split("-", 1)[0])
    if code is None or code not in COURSE_LANGUAGES:
        raise LanguageError.of("language.unsupported", value=repr(value), supported=", ".join(COURSE_LANGUAGES))
    return code


def resolve_language(url: str, explicit: str | None) -> str:
    """Return the language code or raise :class:`LanguageError` with an instruction to ask the user."""
    if explicit is not None and str(explicit).strip():
        return normalize_language(str(explicit))
    detected = detect_language(url)
    if detected is None:
        raise LanguageError.of("language.ask")
    try:
        return normalize_language(detected)
    except LanguageError as exc:
        raise LanguageError.of("language.url_unsupported_ask", detected=repr(detected)) from exc
