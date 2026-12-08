"""Localizable progress texts. Message keys and stage names are stable API; only the rendered text varies."""

import locale
import os
from collections.abc import Mapping

UI_LANGUAGES = ("de", "en")
DEFAULT_UI_LANGUAGE = "de"

MESSAGES: Mapping[str, Mapping[str, str]] = {
    "de": {
        "crawl.discovering": "Lerneinheiten auf Microsoft Learn werden ermittelt",
        "structure.discovered": "{count} Lerneinheiten gefunden",
        "structure.chapter": "Kapitel {completed}/{total}: {title}",
        "media.start": "Sprache wird offline erzeugt, Visuals werden gerendert",
        "media.chapter": "Audio und Visuals: Kapitel {completed}/{total}",
        "phase.draft": "Kapitel {chapter}: Text {phaseCompleted}/{phaseTotal} ({elapsedMs} ms) - {title}",
        "phase.synthesis": (
            "Kapitel {chapter}: Sprache {phaseCompleted}/{phaseTotal} Absätze ({elapsedMs} ms) - {title}"
        ),
        "phase.encode": "Kapitel {chapter}: MP3 {phaseCompleted}/{phaseTotal} ({elapsedMs} ms) - {title}",
        "phase.visuals": "Kapitel {chapter}: Visuals {phaseCompleted}/{phaseTotal} ({elapsedMs} ms) - {title}",
        "phase.packaging": "Paket {phaseCompleted}/{phaseTotal} ({elapsedMs} ms)",
        "completed": "Fertig: {title}",
        "cli.url_not_allowed": "Fehler: URL nicht erlaubt (nur https://learn.microsoft.com): {url}",
        "cli.error": "Fehler: {error}",
        "cli.retitle_usage": "Fehler: --title, --exam-code und/oder --source-url angeben",
        "cli.lexicon_unavailable": "Fehler: Aussprache-Lexikon nicht verfügbar: {error}",
        "cli.lexicon_empty": "Fehler: Aussprache-Lexikon ist leer oder wird nicht angewendet",
        "cli.course_language": "Kurssprache: {language}",
    },
    "en": {
        "crawl.discovering": "Discovering Microsoft Learn units",
        "structure.discovered": "{count} units discovered",
        "structure.chapter": "Chapter {completed}/{total}: {title}",
        "media.start": "Synthesizing offline speech and rendering visuals",
        "media.chapter": "Audio and visuals: chapter {completed}/{total}",
        "phase.draft": "Chapter {chapter}: text {phaseCompleted}/{phaseTotal} ({elapsedMs} ms) - {title}",
        "phase.synthesis": (
            "Chapter {chapter}: speech {phaseCompleted}/{phaseTotal} paragraphs ({elapsedMs} ms) - {title}"
        ),
        "phase.encode": "Chapter {chapter}: MP3 {phaseCompleted}/{phaseTotal} ({elapsedMs} ms) - {title}",
        "phase.visuals": "Chapter {chapter}: visuals {phaseCompleted}/{phaseTotal} ({elapsedMs} ms) - {title}",
        "phase.packaging": "Package {phaseCompleted}/{phaseTotal} ({elapsedMs} ms)",
        "completed": "Done: {title}",
        "cli.url_not_allowed": "error: URL not allowed (https://learn.microsoft.com only): {url}",
        "cli.error": "error: {error}",
        "cli.retitle_usage": "error: specify --title, --exam-code and/or --source-url",
        "cli.lexicon_unavailable": "error: pronunciation lexicon unavailable: {error}",
        "cli.lexicon_empty": "error: pronunciation lexicon is empty or not applied",
        "cli.course_language": "Course language: {language}",
    },
}


def resolve_ui_language(language: str | None = None) -> str:
    """Explicit value, then CARLEARN_STUDIO_UI_LANGUAGE, then German; unknown values fall back to German."""
    candidate = (language or os.environ.get("CARLEARN_STUDIO_UI_LANGUAGE") or DEFAULT_UI_LANGUAGE).strip().lower()
    candidate = candidate.replace("_", "-").split("-", 1)[0]
    return candidate if candidate in UI_LANGUAGES else DEFAULT_UI_LANGUAGE


def system_ui_language() -> str | None:
    """Language of the OS locale, e.g. de_DE -> de; None when unknown or unsupported."""
    try:
        name = locale.getlocale()[0] or os.environ.get("LANG") or ""
    except ValueError:
        return None
    candidate = name.replace("_", "-").split("-", 1)[0].lower()
    if candidate in UI_LANGUAGES:
        return candidate
    # Windows reports names such as "German_Germany" or "English_United States".
    return {"german": "de", "english": "en"}.get(candidate)


def resolve_cli_language(language: str | None = None) -> str:
    """CLI order: --lang, then CARLEARN_STUDIO_UI_LANGUAGE, then the OS locale, then German."""
    return resolve_ui_language(language or os.environ.get("CARLEARN_STUDIO_UI_LANGUAGE") or system_ui_language())


def localize(key: str, language: str, params: Mapping[str, str | int]) -> str:
    catalog = MESSAGES[resolve_ui_language(language)]
    return catalog[key].format_map(dict(params))
