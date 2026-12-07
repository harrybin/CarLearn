"""Localizable progress texts. Message keys and stage names are stable API; only the rendered text varies."""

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
        "completed": "Fertig: {title}",
    },
    "en": {
        "crawl.discovering": "Discovering Microsoft Learn units",
        "structure.discovered": "{count} units discovered",
        "structure.chapter": "Chapter {completed}/{total}: {title}",
        "media.start": "Synthesizing offline speech and rendering visuals",
        "media.chapter": "Audio and visuals: chapter {completed}/{total}",
        "completed": "Done: {title}",
    },
}


def resolve_ui_language(language: str | None = None) -> str:
    """Explicit value, then CARLEARN_STUDIO_UI_LANGUAGE, then German; unknown values fall back to German."""
    candidate = (language or os.environ.get("CARLEARN_STUDIO_UI_LANGUAGE") or DEFAULT_UI_LANGUAGE).strip().lower()
    candidate = candidate.replace("_", "-").split("-", 1)[0]
    return candidate if candidate in UI_LANGUAGES else DEFAULT_UI_LANGUAGE


def localize(key: str, language: str, params: Mapping[str, str | int]) -> str:
    catalog = MESSAGES[resolve_ui_language(language)]
    return catalog[key].format_map(dict(params))
