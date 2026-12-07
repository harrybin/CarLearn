"""Language resolution: explicit choice > Microsoft Learn locale in the URL > ask the user."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

SUPPORTED_LANGUAGES: dict[str, str] = {"de": "Deutsch", "en": "Englisch"}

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

# Mirrors carlearn_studio.language.detect_language (Studio is not importable inside Hermes' venv).
_LOCALE = re.compile(r"^/([a-z]{2,3})-([a-z]{2}|[0-9]{3})(?:/|$)", re.IGNORECASE)

ASK_LANGUAGE_MESSAGE = (
    "Die Sprache des Lernpakets ist nicht angegeben und aus der URL nicht ersichtlich. "
    "Frage den Nutzer, ob das Lernpaket auf Deutsch (de) oder Englisch (en) erstellt werden soll, "
    "und rufe carlearn_create_package danach mit language erneut auf."
)


class LanguageError(ValueError):
    """The language is missing or unsupported."""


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
    if code is None or code not in SUPPORTED_LANGUAGES:
        supported = ", ".join(f"{k} ({v})" for k, v in SUPPORTED_LANGUAGES.items())
        raise LanguageError(f"Sprache {value!r} wird nicht unterstützt. Möglich: {supported}.")
    return code


def resolve_language(url: str, explicit: str | None) -> str:
    """Return the language code or raise :class:`LanguageError` with an instruction to ask the user."""
    if explicit is not None and str(explicit).strip():
        return normalize_language(str(explicit))
    detected = detect_language(url)
    if detected is None:
        raise LanguageError(ASK_LANGUAGE_MESSAGE)
    try:
        return normalize_language(detected)
    except LanguageError as exc:
        raise LanguageError(
            f"Die URL ist in der Sprache {detected!r}, die CarLearn noch nicht sprechen kann. " + ASK_LANGUAGE_MESSAGE
        ) from exc
