"""German/English texts for tool results, conversation messages and API errors.

Message keys are stable; only the rendered text varies. Resolution mirrors
``learnontheroad_studio.messages.resolve_ui_language``: explicit value, then the ``ui_language`` setting,
then German; unknown values fall back to German.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Self

UI_LANGUAGES = ("de", "en")
DEFAULT_UI_LANGUAGE = "de"

_DE: dict[str, str] = {
    # language
    "language.name.de": "Deutsch",
    "language.name.en": "Englisch",
    "language.ask": (
        "Die Sprache des Lernpakets ist nicht angegeben und aus der URL nicht ersichtlich. "
        "Frage den Nutzer, ob das Lernpaket auf Deutsch (de) oder Englisch (en) erstellt werden soll, "
        "und rufe carlearn_create_package danach mit language erneut auf."
    ),
    "language.unsupported": "Sprache {value} wird nicht unterstützt. Möglich: {supported}.",
    "language.url_unsupported": "Die URL ist in der Sprache {detected}, die LearnOnTheRoad noch nicht sprechen kann. ",
    # url
    "url.missing": "Es wurde keine URL angegeben.",
    "url.invalid": "Die URL ist ungültig.",
    "url.https_only": "Nur https-URLs sind erlaubt.",
    "url.credentials": "URLs mit Zugangsdaten sind nicht erlaubt.",
    "url.port": "Nur der Standard-Port 443 ist erlaubt.",
    "url.no_host": "Die URL enthält keinen Host.",
    "url.ip_literal": "IP-Adressen sind als Quelle nicht erlaubt.",
    "url.host_not_allowed": "Quelle {host} ist nicht freigegeben. Erlaubt: {allowed}.",
    # working directory
    "workdir.not_absolute": "working_directory muss ein absoluter Pfad ohne '..' sein: {path}",
    "workdir.missing": "Arbeitsverzeichnis {path} ist nicht verfügbar (NAS nicht eingebunden?). Auftrag abgebrochen.",
    "workdir.no_marker": (
        "Arbeitsverzeichnis {path} enthält keine Datei {marker} - NAS-Freigabe nicht eingebunden "
        "oder noch nicht eingerichtet (einmalig: touch {path}/{marker}). Auftrag abgebrochen."
    ),
    "workdir.not_writable": "Arbeitsverzeichnis {path} ist nicht beschreibbar ({reason}). Auftrag abgebrochen.",
    "workdir.not_readable": "Arbeitsverzeichnis {path} ist nicht lesbar ({reason}). Auftrag abgebrochen.",
    "workdir.foreign": (
        "Arbeitsverzeichnis {path} enthält fremde Inhalte ({entries}). Ist die Freigabe-Wurzel statt des "
        "LearnOnTheRoad-Unterordners eingehängt? Nur ein eigenes, leeres Verzeichnis verwenden. Auftrag abgebrochen."
    ),
    "workdir.not_symlink": "{path} ist ein Verzeichnis statt eines Verweises ins Arbeitsverzeichnis.",
    # service
    "job.not_found": "Auftrag nicht gefunden.",
    "package.not_found": "Lernpaket nicht gefunden.",
    "invalid_id": "Ungültige ID.",
    "instructions.not_text": "Hinweise zur Erstellung müssen Text sein.",
    "instructions.too_long": "Hinweise zur Erstellung dürfen höchstens {max} Zeichen haben.",
    "instructions.markup": "Hinweise zur Erstellung dürfen kein Markup und keine Steuerzeichen enthalten.",
    "build.studio_no_instructions": "Diese Studio-Version unterstützt keine Hinweise zur Erstellung.",
    "voice.unsupported": "Stimme {value} wird nicht unterstützt. Möglich: female (weiblich), male (männlich).",
    "build.studio_no_voice": "Diese Studio-Version unterstützt keine Stimmenauswahl.",
    "internal": "Interner Fehler: {detail}",
    "backend.hermes_unavailable": "model_backend=hermes ist in diesem Hermes-Prozess nicht verfügbar.",
    # jobs
    "jobs.too_many": "Es laufen bereits zu viele Aufträge. Bitte später erneut versuchen.",
    "job.queued": "Wartet auf einen freien Build-Platz.",
    "job.started": "Build gestartet.",
    "job.cancelled": "Abgebrochen.",
    "job.failed": "Fehlgeschlagen.",
    "job.interrupted": "Der Auftrag wurde unterbrochen (Hermes neu gestartet?).",
    "job.done": "In LearnOnTheRoad verfügbar.",
    # builder
    "build.studio_missing": (
        "LearnOnTheRoad Studio ist nicht installiert (studio_python nicht gefunden). Siehe docs/hermes.md."
    ),
    "build.studio_import": "learnontheroad_studio ist nicht installiert: {detail}",
    "build.studio_no_llm": "Diese Studio-Version unterstützt model_backend=hermes nicht (kein llm=).",
    "build.timeout": "Zeitlimit von {minutes} Minuten überschritten.",
    "build.exit_code": "Exit-Code {code}",
    "build.detail": "{detail}",
    "build.copilot_auth": "{detail} - Hermes-Secret CARLEARN_COPILOT_TOKEN setzen (siehe docs/hermes.md).",
    "build.bad_result": "Pipeline lieferte keinen gültigen Paketpfad.",
    "build.unknown": "Unbekannter Fehler",
    # package
    "package.too_big": "Paket ist zu groß ({mib} MiB).",
    "package.not_zip": "Ergebnis ist kein ZIP-Archiv.",
    "package.too_many_files": "Paket enthält zu viele Dateien.",
    "package.duplicate": "Doppelter Eintrag {name}.",
    "package.forbidden_entry": "Unerlaubter Eintrag {name}.",
    "package.missing_manifest": "manifest.json oder cues.json fehlt.",
    "package.bad_format": "Manifest hat kein gültiges Format.",
    "package.bad_course_id": "Manifest hat keine gültige Kurs-ID.",
    "package.json_too_big": "{name} ist zu groß.",
    "package.json_invalid": "{name} ist kein gültiges JSON.",
    "package.json_not_object": "{name} ist kein JSON-Objekt.",
    "package.key_type": "Signaturschlüssel hat den falschen Typ.",
    "store.over_quota": "Paket ist größer als das gesamte Speicherkontingent.",
    # tools and conversation
    "tool.created": (
        "Auftrag angenommen. Das Lernpaket wird im Hintergrund erstellt (meist 5-20 Minuten). "
        "Der Fortschritt erscheint als Nachricht; danach ist es in der LearnOnTheRoad-App unter "
        "'Pakete von Hermes' (Wolken-Symbol) verfügbar."
    ),
    "tool.deleted": "Lernpaket gelöscht.",
    "chat.preparing": "⏳ LearnOnTheRoad: Lernpaket wird vorbereitet …",
    "chat.progress": "⏳ LearnOnTheRoad: {progress} % - {message}",
    "chat.done": "✅ LearnOnTheRoad: „{title}“ ist fertig ({duration}) und in LearnOnTheRoad verfügbar.",
    "chat.failed": "❌ LearnOnTheRoad: Lernpaket konnte nicht erstellt werden. {error}",
    "chat.cancelled": "⏹️ LearnOnTheRoad: Auftrag abgebrochen.",
    "command.summary": "LearnOnTheRoad: {count} Pakete, {mb} MB belegt.",
    "command.fingerprint": "Signaturschlüssel-Fingerprint: {fingerprint}…",
    "command.error": "LearnOnTheRoad: Fehler - {detail}",
    "llm.copilot_only": (
        "LearnOnTheRoad verwendet ausschließlich GitHub Copilot; Hermes lieferte Provider {provider}. "
        "Setze auxiliary.carlearn.provider: copilot."
    ),
    # registration
    "skill.description": "Lernpakete für LearnOnTheRoad aus Microsoft Learn erstellen",
    "command.description": "LearnOnTheRoad-Lernpakete anzeigen",
    "aux.description": "KI-Anfragen beim Erstellen von LearnOnTheRoad-Lernpaketen (nur GitHub Copilot).",
    "tool.create.description": (
        "Erzeugt aus einer Lernseite (Microsoft Learn: Modul, Lernpfad, Zertifizierungs-/Prüfungsseite) "
        "ein LearnOnTheRoad-Lernpaket (Hörbuch mit Visuals) im Hintergrund. Das Paket steht danach direkt in der "
        "LearnOnTheRoad-App zum Download bereit. "
        "SPRACHE: Gib 'language' an, wenn der Nutzer sie genannt hat. Enthält die URL keinen Sprachpfad wie "
        "'/de-de/' oder '/en-us/' und hat der Nutzer keine Sprache genannt, MUSST du den Nutzer zuerst fragen "
        "('Deutsch oder Englisch?') und darfst das Tool erst danach aufrufen. Unterstützt: de, en. "
        "Das Tool kehrt sofort mit einer Auftrags-ID zurück; der Build dauert mehrere Minuten."
    ),
    "tool.create.url": "https-URL der Lernseite, z. B. https://learn.microsoft.com/de-de/training/...",
    "tool.create.language": (
        "Kurssprache des Lernpakets (Sprache des Hörbuchs). Weglassen nur, wenn die URL die Sprache eindeutig enthält."
    ),
    "tool.create.voice": (
        "Stimme des Hörbuchs: female (weiblich) oder male (männlich). Nur angeben, wenn der Nutzer eine Stimme "
        "wünscht; weglassen = Plugin-Einstellung voice bzw. Standardstimme der Sprache (de: männlich, en: weiblich)."
    ),
    "tool.create.ui_language": (
        "Sprache, in der du mit dem Nutzer sprichst (de/en), für Fortschrittsmeldungen. "
        "Weglassen = Plugin-Einstellung ui_language."
    ),
    "tool.status.description": (
        "Zeigt Status und Fortschritt von LearnOnTheRoad-Aufträgen. Ohne job_id: die letzten Aufträge."
    ),
    "tool.status.job_id": "Auftrags-ID aus carlearn_create_package (optional).",
    "tool.status.cancel": "true bricht den laufenden Auftrag ab.",
    "tool.list.description": (
        "Listet die fertigen LearnOnTheRoad-Lernpakete, die die App herunterladen kann (Titel, Sprache, Dauer, Größe)."
    ),
    "tool.delete.description": (
        "Löscht ein fertiges LearnOnTheRoad-Lernpaket vom Hermes-Speicher. Nur nach ausdrücklicher Bitte des Nutzers."
    ),
    "tool.delete.package_id": "ID aus carlearn_list_packages.",
}

_EN: dict[str, str] = {
    "language.name.de": "German",
    "language.name.en": "English",
    "language.ask": (
        "The course language is neither given nor evident from the URL. "
        "Ask the user whether the learning package should be created in German (de) or English (en), "
        "then call carlearn_create_package again with language."
    ),
    "language.unsupported": "Language {value} is not supported. Possible: {supported}.",
    "language.url_unsupported": "The URL is in language {detected}, which LearnOnTheRoad cannot speak yet. ",
    "url.missing": "No URL was given.",
    "url.invalid": "The URL is invalid.",
    "url.https_only": "Only https URLs are allowed.",
    "url.credentials": "URLs with credentials are not allowed.",
    "url.port": "Only the default port 443 is allowed.",
    "url.no_host": "The URL has no host.",
    "url.ip_literal": "IP addresses are not allowed as a source.",
    "url.host_not_allowed": "Source {host} is not allowed. Allowed: {allowed}.",
    "workdir.not_absolute": "working_directory must be an absolute path without '..': {path}",
    "workdir.missing": "Working directory {path} is not available (NAS not mounted?). Job aborted.",
    "workdir.no_marker": (
        "Working directory {path} has no {marker} file - NAS share not mounted "
        "or not set up yet (once: touch {path}/{marker}). Job aborted."
    ),
    "workdir.not_writable": "Working directory {path} is not writable ({reason}). Job aborted.",
    "workdir.not_readable": "Working directory {path} is not readable ({reason}). Job aborted.",
    "workdir.foreign": (
        "Working directory {path} contains foreign content ({entries}). Is the share root mounted instead of "
        "its LearnOnTheRoad subfolder? Use a dedicated, empty directory only. Job aborted."
    ),
    "workdir.not_symlink": "{path} is a directory instead of a link into the working directory.",
    "job.not_found": "Job not found.",
    "package.not_found": "Learning package not found.",
    "invalid_id": "Invalid ID.",
    "instructions.not_text": "Authoring notes must be text.",
    "instructions.too_long": "Authoring notes may have at most {max} characters.",
    "instructions.markup": "Authoring notes must not contain markup or control characters.",
    "build.studio_no_instructions": "This Studio version does not support authoring notes.",
    "voice.unsupported": "Voice {value} is not supported. Possible: female, male.",
    "build.studio_no_voice": "This Studio version does not support voice selection.",
    "internal": "Internal error: {detail}",
    "backend.hermes_unavailable": "model_backend=hermes is not available in this Hermes process.",
    "jobs.too_many": "Too many jobs are already running. Please try again later.",
    "job.queued": "Waiting for a free build slot.",
    "job.started": "Build started.",
    "job.cancelled": "Cancelled.",
    "job.failed": "Failed.",
    "job.interrupted": "The job was interrupted (Hermes restarted?).",
    "job.done": "Available in LearnOnTheRoad.",
    "build.studio_missing": "LearnOnTheRoad Studio is not installed (studio_python not found). See docs/hermes.md.",
    "build.studio_import": "learnontheroad_studio is not installed: {detail}",
    "build.studio_no_llm": "This Studio version does not support model_backend=hermes (no llm=).",
    "build.timeout": "Time limit of {minutes} minutes exceeded.",
    "build.exit_code": "Exit code {code}",
    "build.detail": "{detail}",
    "build.copilot_auth": "{detail} - set the Hermes secret CARLEARN_COPILOT_TOKEN (see docs/hermes.md).",
    "build.bad_result": "The pipeline did not return a valid package path.",
    "build.unknown": "Unknown error",
    "package.too_big": "Package is too large ({mib} MiB).",
    "package.not_zip": "Result is not a ZIP archive.",
    "package.too_many_files": "Package contains too many files.",
    "package.duplicate": "Duplicate entry {name}.",
    "package.forbidden_entry": "Forbidden entry {name}.",
    "package.missing_manifest": "manifest.json or cues.json is missing.",
    "package.bad_format": "Manifest has no valid format.",
    "package.bad_course_id": "Manifest has no valid course ID.",
    "package.json_too_big": "{name} is too large.",
    "package.json_invalid": "{name} is not valid JSON.",
    "package.json_not_object": "{name} is not a JSON object.",
    "package.key_type": "Signing key has the wrong type.",
    "store.over_quota": "Package is larger than the whole storage quota.",
    "tool.created": (
        "Job accepted. The learning package is being built in the background (usually 5-20 minutes). "
        "Progress appears as a message; afterwards it is available in the LearnOnTheRoad app under "
        "'Packages from Hermes' (cloud icon)."
    ),
    "tool.deleted": "Learning package deleted.",
    "chat.preparing": "⏳ LearnOnTheRoad: preparing learning package …",
    "chat.progress": "⏳ LearnOnTheRoad: {progress} % - {message}",
    "chat.done": "✅ LearnOnTheRoad: “{title}” is ready ({duration}) and available in LearnOnTheRoad.",
    "chat.failed": "❌ LearnOnTheRoad: the learning package could not be created. {error}",
    "chat.cancelled": "⏹️ LearnOnTheRoad: job cancelled.",
    "command.summary": "LearnOnTheRoad: {count} packages, {mb} MB used.",
    "command.fingerprint": "Signing key fingerprint: {fingerprint}…",
    "command.error": "LearnOnTheRoad: error - {detail}",
    "llm.copilot_only": (
        "LearnOnTheRoad only uses GitHub Copilot; Hermes returned provider {provider}. "
        "Set auxiliary.carlearn.provider: copilot."
    ),
    "skill.description": "Create LearnOnTheRoad learning packages from Microsoft Learn",
    "command.description": "Show LearnOnTheRoad learning packages",
    "aux.description": "AI requests while creating LearnOnTheRoad learning packages (GitHub Copilot only).",
    "tool.create.description": (
        "Builds a LearnOnTheRoad learning package (audiobook with visuals) in the background from a learning page "
        "(Microsoft Learn: module, learning path, certification/exam page). The package is then available for "
        "download in the LearnOnTheRoad app. "
        "LANGUAGE: pass 'language' if the user named one. If the URL has no locale path such as '/de-de/' or "
        "'/en-us/' and the user named no language, you MUST ask the user first ('German or English?') and only "
        "then call the tool. Supported: de, en. "
        "The tool returns a job ID immediately; the build takes several minutes."
    ),
    "tool.create.url": "https URL of the learning page, e.g. https://learn.microsoft.com/en-us/training/...",
    "tool.create.language": (
        "Course language of the package (language of the audiobook). Omit only if the URL clearly contains it."
    ),
    "tool.create.voice": (
        "Narrator voice: female or male. Only pass it when the user asks for a voice; omit = plugin setting "
        "voice or the language's default voice (de: male, en: female)."
    ),
    "tool.create.ui_language": (
        "Language you use with the user (de/en), for progress messages. Omit = plugin setting ui_language."
    ),
    "tool.status.description": (
        "Shows status and progress of LearnOnTheRoad jobs. Without job_id: the most recent jobs."
    ),
    "tool.status.job_id": "Job ID from carlearn_create_package (optional).",
    "tool.status.cancel": "true cancels the running job.",
    "tool.list.description": (
        "Lists the finished LearnOnTheRoad learning packages the app can download (title, language, duration, size)."
    ),
    "tool.delete.description": (
        "Deletes a finished LearnOnTheRoad learning package from Hermes storage. Only when the user explicitly asks."
    ),
    "tool.delete.package_id": "ID from carlearn_list_packages.",
}

for _catalog in (_DE, _EN):
    _catalog["language.url_unsupported_ask"] = _catalog["language.url_unsupported"] + _catalog["language.ask"]

MESSAGES: Mapping[str, Mapping[str, str]] = {"de": _DE, "en": _EN}


def resolve_ui_language(value: str | None, default: str = DEFAULT_UI_LANGUAGE) -> str:
    """``de``/``en`` from a code, locale (``en-US``) or Accept-Language header; otherwise ``default``."""
    fallback = default if default in UI_LANGUAGES else DEFAULT_UI_LANGUAGE
    for part in (value or "").split(","):
        tag = part.split(";", 1)[0].strip().lower().replace("_", "-").split("-", 1)[0]
        if tag in UI_LANGUAGES:
            return tag
        if tag:
            break
    return fallback


def t(key: str, language: str, **params: Any) -> str:
    catalog = MESSAGES.get(language, MESSAGES[DEFAULT_UI_LANGUAGE])
    return catalog[key].format_map(params)


class LocalizedError(Exception):
    """Exception that can be re-rendered in another UI language; ``str()`` is the German default text."""

    l10n: tuple[str, dict[str, Any]] | None = None

    @classmethod
    def of(cls, key: str, **params: Any) -> Self:
        exc = cls(t(key, DEFAULT_UI_LANGUAGE, **params))
        exc.l10n = (key, params)
        return exc


def render(exc: BaseException, language: str) -> str:
    l10n = getattr(exc, "l10n", None)
    if l10n is None:
        return str(exc)
    key, params = l10n
    return t(key, language, **params)
