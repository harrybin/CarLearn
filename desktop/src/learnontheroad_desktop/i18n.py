"""German/English texts for desktop messages. German is the fallback, matching the UI."""

import json
import locale
import os
import sys
from pathlib import Path
from typing import Literal

Language = Literal["de", "en"]
SETTINGS = ("system", "de", "en")

CATALOG: dict[str, dict[str, str]] = {
    "de": {
        "title.control": "Der Kurstitel darf keine Steuerzeichen enthalten",
        "title.length": "Der Kurstitel darf höchstens 200 Zeichen lang sein",
        "code.format": "Prüfungscode im Format GH-200 oder AB-730 angeben (oder leer lassen)",
        "notes.control": "Die Hinweise dürfen keine Steuerzeichen enthalten",
        "notes.length": "Die Hinweise dürfen höchstens {max} Zeichen lang sein",
        "notes.markup": "Die Hinweise dürfen kein Markup, keinen Code und keine <<< / >>> enthalten",
        "url.invalid": "Bitte eine gültige https-Adresse angeben",
        "request.url": "Nur Kurs- oder Lerneinheiten-Adressen von https://learn.microsoft.com werden unterstützt",
        "request.language": "Bitte Deutsch oder Englisch wählen",
        "request.voice": "Bitte eine männliche oder weibliche Stimme wählen",
        "language.invalid": "Unbekannte Sprache",
        "close.prompt": (
            "„{title}“ wird gerade erzeugt.\n\n"
            "Beim Schließen wird die Produktion angehalten. Fertige Kapitel bleiben erhalten; "
            "mit „Produktion fortsetzen“ geht es später weiter.\n\n"
            "LearnOnTheRoad Studio trotzdem schließen?"
        ),
        "job.defaultTitle": "Lernkurs",
        "job.newTitle": "Neuer Lernkurs",
        "job.interrupted": "Produktion unterbrochen (App beendet). Fertige Kapitel werden beim Fortsetzen übernommen.",
        "job.packageMissing": "Paketdatei fehlt. Bitte erneut erzeugen.",
        "job.alreadyRunning": "Ein Kurs wird bereits erzeugt. Bitte zuerst abbrechen.",
        "job.notResumable": "Dieser Auftrag kann nicht fortgesetzt werden",
        "job.starting": "Studio startet …",
        "job.cancelled": "Abgebrochen. Entwürfe bleiben zum Fortsetzen erhalten.",
        "job.ready": "Paket bereit",
        "job.workerExit": "Worker beendet (Exit {code}); bitte fortsetzen.",
        "job.notRunning": "Auftrag läuft nicht",
        "job.cancelRequested": "Abbruch angefordert; laufender Schritt wird beendet …",
        "job.discardOnly": "Nur unterbrochene oder fehlgeschlagene Aufträge können verworfen werden",
        "worker.protocol": "Worker-Protokollfehler: {error}",
        "worker.loading": "Studio-Bibliotheken werden geladen …",
        "worker.notesUnsupported": "Diese Studio-Version unterstützt noch keine Hinweise zur Erstellung",
        "worker.parallelismUnsupported": "Diese Studio-Version unterstützt noch keine einstellbare Kapitelparallelität",
        "worker.voiceUnsupported": "Diese Studio-Version unterstützt noch keine Stimmenauswahl",
        "worker.failed": "Worker fehlgeschlagen",
        "task.failed": "Studio-Aufgabe fehlgeschlagen",
        "course.notFound": "Kurs nicht gefunden",
        "delete.running": "Produktion läuft noch. Erst anhalten oder Löschen bestätigen.",
        "delete.inUse": "Dateien sind noch in Benutzung; bitte später erneut löschen",
        "pair.running": "Kopplung läuft bereits. Für neuen QR-Code zuerst stoppen.",
        "pair.noHost": (
            "Keine private WLAN- oder LAN-Adresse gefunden. PC mit dem Heimnetz verbinden "
            "oder unter „Erweitert“ eine Adresse eingeben."
        ),
        "pair.host": "Private IPv4-Adresse dieses PCs im WLAN wählen (zum Beispiel 192.168.1.20)",
        "pair.port": "Port muss zwischen 1024 und 65535 liegen",
        "send.onlyFinished": "Nur fertige Hörkurse können gesendet werden",
        "rename.onlyFinished": "Nur fertige Hörkurse können umbenannt werden",
        "rename.transferring": "Der Kurs wird gerade übertragen. Bitte danach umbenennen.",
        "source.missing": "Für diesen Kurs ist keine Original-Adresse gespeichert",
        "play.onlyFinished": "Nur fertige Hörkurse können abgespielt werden",
        "package.missing": "Paketdatei fehlt",
        "auth.failed": "Copilot-Anmeldung fehlgeschlagen",
        "copilot.missing": "Copilot CLI fehlt. Bitte CLI installieren oder einen Token hinterlegen.",
        "explorer.windowsOnly": "Der Explorer ist nur unter Windows verfügbar",
        "token.vault": "Token-Speicherung erfordert den Windows Credential Manager",
        "token.invalid": "Der Token muss 10–4096 Zeichen ohne Leerzeichen enthalten",
        "log.started": "Auftrag gestartet: {id}",
        "log.saveFailed": "Status konnte nicht gespeichert werden: {error}",
        "log.discarded": "Auftrag verworfen: {id}",
        "log.deleteStopping": "Laufende Produktion wird zum Löschen beendet: {title}",
        "log.deleted": "Gelöscht: {title} (auf dem Handy bleibt der Kurs erhalten)",
        "log.pairStarted": "HTTPS-Freigabe gestartet ({address}).",
        "log.pairStopped": "HTTPS-Freigabe gestoppt.",
        "log.phonePaired": "Handy gekoppelt.",
        "log.received": "Auf dem Handy: {title}",
        "log.send": "An Handy senden: {title}",
        "log.unpaired": "Kopplung aufgehoben; Zugangstoken widerrufen.",
        "log.renamed": "Umbenannt: {title}",
        "log.language": "Sprache: {language}",
        "net.wlan": "WLAN",
        "net.ethernet": "Ethernet",
        "net.other": "Netzwerk",
        "net.virtual": "virtuell",
        "preview.text": "Paket enthält ungültigen Text",
        "preview.timestamps": "Paket enthält ungültige Zeitmarken",
        "preview.tooMany": "Paket enthält zu viele Dateien",
        "preview.signature": "Signatur ungültig: Paket stammt nicht von diesem Studio",
        "preview.format": "Unbekanntes Paketformat",
        "preview.noChecksums": "Paket ohne Prüfsummen",
        "preview.fileMissing": "Datei fehlt im Paket: {name}",
        "preview.tooLarge": "Datei zu groß: {name}",
        "preview.notSigned": "Datei nicht im signierten Manifest: {name}",
        "preview.checksum": "Prüfsumme stimmt nicht: {name}",
        "preview.mediaPath": "Ungültiger Medienpfad im Paket",
        "preview.cues": "cues.json ist ungültig",
        "preview.chapter": "Ungültiges Kapitel im Paket",
        "preview.noChapters": "Paket enthält keine Kapitel",
        "preview.chapterId": "Ungültige Kapitel-ID",
        "preview.chapterNotFound": "Kapitel nicht gefunden",
        "preview.unknownVisual": "Cue verweist auf ein unbekanntes Visual",
        "preview.cueOutside": "Cue liegt außerhalb des Kapitels",
        "app.uiMissing": "UI fehlt. Bitte in desktop zuerst npm ci und npm run build ausführen.",
        "app.windowFailed": "WebView2-Fenster konnte nicht erstellt werden",
        "app.running": "LearnOnTheRoad Studio läuft bereits.",
        "app.startError": "LearnOnTheRoad Studio – Startfehler",
        "app.startTimeout": (
            "Die Oberfläche wurde nicht innerhalb von {seconds} Sekunden geladen. Bitte Studio erneut starten."
        ),
        "splash.runtime": "Laufzeitumgebung wird vorbereitet …",
        "splash.ui": "Oberfläche wird geladen …",
        "runtime.assembly": (
            "Installationsdatei fehlt: {name}. Bitte das vollständige Studio-Setup erneut ausführen. "
            "Python muss nicht installiert werden."
        ),
        "runtime.python": (
            "Die gebündelte Python-Laufzeit ist inkompatibel. Bitte das Windows-{arch}-Setup erneut ausführen "
            "(Python 3.12 ist enthalten)."
        ),
        "runtime.windows": (
            "Dieses Studio-Paket ({arch}) benötigt {windows} auf einem passenden PC. Bitte das Setup für die "
            "Windows-Architektur dieses PCs verwenden: LearnOnTheRoad-Studio-Setup-<Version>-windows-x64.exe "
            "oder LearnOnTheRoad-Studio-Setup-<Version>-windows-arm64.exe."
        ),
        "runtime.net": (
            "Microsoft .NET Framework {version} oder neuer fehlt. Bitte Windows aktualisieren und Setup erneut starten."
        ),
        "runtime.webview": (
            "Microsoft Edge WebView2 Evergreen Runtime fehlt. Bitte von "
            "https://developer.microsoft.com/microsoft-edge/webview2/ installieren und Studio erneut starten."
        ),
        "runtime.gui": (
            "WebView2 konnte die lokale Oberfläche nicht laden. "
            "Bitte WebView2 reparieren und Studio-Setup erneut ausführen."
        ),
        "update.version": "Ungültige Versionsnummer.",
        "update.release": "Keine gültige stabile GitHub-Version mit Setup und SHA256SUMS.txt gefunden.",
        "update.checksum": "Prüfsumme fehlt oder stimmt nicht. Installation wurde nicht verändert.",
        "update.signature": (
            "Die Signatur des Updates ist ungültig oder stammt von einem anderen Herausgeber. "
            "Installation wurde nicht verändert."
        ),
        "update.archive": "Ungültige oder unsichere Installationsdateien.",
        "update.conflict": (
            "Update würde eine fremde Datei überschreiben: {name}. Bitte diese Datei verschieben und erneut versuchen."
        ),
        "update.recovered": "Unterbrochenes Update zurückgesetzt. Bitte Update erneut herunterladen.",
        "update.health": "Startprüfung fehlgeschlagen; vorherige Programmdateien werden wiederhergestellt.",
        "update.installed": "Update installiert. Studio wurde neu gestartet.",
        "update.failed": "Update fehlgeschlagen: {error}",
        "update.setup": "Windows-Setup fehlgeschlagen (Exit {code}). Siehe setup.log im Update-Ordner.",
        "update.busy": "Eine Update-Prüfung oder Installation läuft bereits.",
        "update.unsupported": "Automatische Updates sind nur in der installierten Windows-App verfügbar.",
        "update.notReady": "Bitte zuerst das Update herunterladen und prüfen.",
        "update.active": (
            "Produktion läuft. Update erst nach Abschluss installieren; Aufträge werden nicht unterbrochen."
        ),
        "update.rollback": (
            "Wiederherstellung fehlgeschlagen: {error}. Programm nicht starten; Update-Helfer erneut ausführen."
        ),
    },
    "en": {
        "title.control": "The course title must not contain control characters",
        "title.length": "The course title may be at most 200 characters long",
        "code.format": "Enter an exam code like GH-200 or AB-730 (or leave it empty)",
        "notes.control": "The notes must not contain control characters",
        "notes.length": "The notes may be at most {max} characters long",
        "notes.markup": "The notes must not contain markup, code or <<< / >>>",
        "url.invalid": "Please enter a valid https address",
        "request.url": "Only course or unit addresses on https://learn.microsoft.com are supported",
        "request.language": "Please choose German or English",
        "request.voice": "Please choose a male or female voice",
        "language.invalid": "Unknown language",
        "close.prompt": (
            "“{title}” is being produced.\n\n"
            "Closing stops the production. Finished chapters are kept; "
            "“Resume production” continues later.\n\n"
            "Close LearnOnTheRoad Studio anyway?"
        ),
        "job.defaultTitle": "Course",
        "job.newTitle": "New course",
        "job.interrupted": "Production interrupted (app closed). Finished chapters are reused when resuming.",
        "job.packageMissing": "Package file missing. Please produce it again.",
        "job.alreadyRunning": "A course is already being produced. Please stop it first.",
        "job.notResumable": "This job can't be resumed",
        "job.starting": "Studio is starting …",
        "job.cancelled": "Stopped. Drafts are kept for resuming.",
        "job.ready": "Package ready",
        "job.workerExit": "Worker ended (exit {code}); please resume.",
        "job.notRunning": "Job is not running",
        "job.cancelRequested": "Stop requested; finishing the current step …",
        "job.discardOnly": "Only interrupted or failed jobs can be discarded",
        "worker.protocol": "Worker protocol error: {error}",
        "worker.loading": "Loading Studio libraries …",
        "worker.notesUnsupported": "This Studio version doesn't support authoring notes yet",
        "worker.parallelismUnsupported": "This Studio version doesn't support configurable chapter parallelism yet",
        "worker.voiceUnsupported": "This Studio version doesn't support voice selection yet",
        "worker.failed": "Worker failed",
        "task.failed": "Studio task failed",
        "course.notFound": "Course not found",
        "delete.running": "The production is still running. Stop it first or confirm the delete.",
        "delete.inUse": "Files are still in use; please try deleting again later",
        "pair.running": "Pairing is already running. Stop it first for a new QR code.",
        "pair.noHost": (
            "No private Wi-Fi or LAN address found. Connect the PC to your home network "
            "or enter an address under “Advanced”."
        ),
        "pair.host": "Choose this PC's private Wi-Fi IPv4 address (for example 192.168.1.20)",
        "pair.port": "Port must be between 1024 and 65535",
        "send.onlyFinished": "Only finished audio courses can be sent",
        "rename.onlyFinished": "Only finished audio courses can be renamed",
        "rename.transferring": "The course is being transferred. Please rename it afterwards.",
        "source.missing": "No original address is stored for this course",
        "play.onlyFinished": "Only finished audio courses can be played",
        "package.missing": "Package file missing",
        "auth.failed": "Copilot sign-in failed",
        "copilot.missing": "Copilot CLI is missing. Please install the CLI or store a token.",
        "explorer.windowsOnly": "Explorer is available only on Windows",
        "token.vault": "Token storage requires Windows Credential Manager",
        "token.invalid": "The token must contain 10–4096 characters without whitespace",
        "log.started": "Job started: {id}",
        "log.saveFailed": "Could not save status: {error}",
        "log.discarded": "Job discarded: {id}",
        "log.deleteStopping": "Stopping the running production to delete it: {title}",
        "log.deleted": "Deleted: {title} (the course stays on the phone)",
        "log.pairStarted": "HTTPS sharing started ({address}).",
        "log.pairStopped": "HTTPS sharing stopped.",
        "log.phonePaired": "Phone paired.",
        "log.received": "On the phone: {title}",
        "log.send": "Send to phone: {title}",
        "log.unpaired": "Unpaired; access token revoked.",
        "log.renamed": "Renamed: {title}",
        "log.language": "Language: {language}",
        "net.wlan": "Wi-Fi",
        "net.ethernet": "Ethernet",
        "net.other": "Network",
        "net.virtual": "virtual",
        "preview.text": "Package contains invalid text",
        "preview.timestamps": "Package contains invalid timestamps",
        "preview.tooMany": "Package contains too many files",
        "preview.signature": "Invalid signature: package was not created by this Studio",
        "preview.format": "Unknown package format",
        "preview.noChecksums": "Package without checksums",
        "preview.fileMissing": "File missing in package: {name}",
        "preview.tooLarge": "File too large: {name}",
        "preview.notSigned": "File not in the signed manifest: {name}",
        "preview.checksum": "Checksum mismatch: {name}",
        "preview.mediaPath": "Invalid media path in package",
        "preview.cues": "cues.json is invalid",
        "preview.chapter": "Invalid chapter in package",
        "preview.noChapters": "Package contains no chapters",
        "preview.chapterId": "Invalid chapter ID",
        "preview.chapterNotFound": "Chapter not found",
        "preview.unknownVisual": "Cue refers to an unknown visual",
        "preview.cueOutside": "Cue lies outside the chapter",
        "app.uiMissing": "UI missing. In desktop, run npm ci and npm run build first.",
        "app.windowFailed": "WebView2 window could not be created",
        "app.running": "LearnOnTheRoad Studio is already running.",
        "app.startError": "LearnOnTheRoad Studio – startup error",
        "app.startTimeout": "The user interface did not load within {seconds} seconds. Please start Studio again.",
        "splash.runtime": "Preparing runtime …",
        "splash.ui": "Loading user interface …",
        "runtime.assembly": (
            "Installation file missing: {name}. Run the complete Studio setup again. You do not need to install Python."
        ),
        "runtime.python": (
            "The bundled Python runtime is incompatible. Run the Windows-{arch} setup again (Python 3.12 is included)."
        ),
        "runtime.windows": (
            "This Studio package ({arch}) requires {windows} on a matching PC. Use the setup for this PC's Windows "
            "architecture: LearnOnTheRoad-Studio-Setup-<version>-windows-x64.exe or "
            "LearnOnTheRoad-Studio-Setup-<version>-windows-arm64.exe."
        ),
        "runtime.net": "Microsoft .NET Framework {version} or newer is missing. Update Windows and run setup again.",
        "runtime.webview": (
            "Microsoft Edge WebView2 Evergreen Runtime is missing. Install it from "
            "https://developer.microsoft.com/microsoft-edge/webview2/ and restart Studio."
        ),
        "runtime.gui": "WebView2 could not load the local interface. Repair WebView2 and run Studio setup again.",
        "update.version": "Invalid version number.",
        "update.release": "No valid stable GitHub release with setup and SHA256SUMS.txt found.",
        "update.checksum": "Checksum missing or incorrect. The installation was not changed.",
        "update.signature": (
            "The update signature is invalid or from a different publisher. The installation was not changed."
        ),
        "update.archive": "Invalid or unsafe installation files.",
        "update.conflict": "Update would overwrite an unrelated file: {name}. Move that file and try again.",
        "update.recovered": "Interrupted update rolled back. Download the update again.",
        "update.health": "Startup check failed; restoring previous program files.",
        "update.installed": "Update installed. Studio was restarted.",
        "update.failed": "Update failed: {error}",
        "update.setup": "Windows setup failed (exit {code}). See setup.log in the update directory.",
        "update.busy": "An update check or installation is already running.",
        "update.unsupported": "Automatic updates are only available in the installed Windows app.",
        "update.notReady": "Download and verify the update first.",
        "update.active": "Production is active. Install after it finishes; jobs will not be interrupted.",
        "update.rollback": "Rollback failed: {error}. Do not start Studio; run the update helper again.",
    },
}

_current: Language = "de"


def as_language(value: object) -> Language:
    return "en" if value == "en" else "de"


def system_language() -> Language:
    """Windows display language; German unless it is English."""
    if sys.platform == "win32":
        import ctypes

        primary = int(ctypes.windll.kernel32.GetUserDefaultUILanguage()) & 0x3FF
        return "en" if primary == 0x09 else "de"
    code = (locale.getlocale()[0] or os.environ.get("LANG") or "").lower()
    return "en" if code.startswith("en") else "de"


def resolve(setting: str) -> Language:
    return system_language() if setting == "system" else as_language(setting)


def read_setting(root: Path) -> str:
    try:
        setting = json.loads((root / "settings.json").read_text(encoding="utf-8")).get("uiLanguage")
    except (OSError, ValueError, AttributeError):
        return "system"
    return setting if setting in SETTINGS else "system"


def write_setting(root: Path, setting: str) -> None:
    if setting not in SETTINGS:
        raise ValueError(tr("language.invalid"))
    path = root / "settings.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"uiLanguage": setting}), encoding="utf-8")
    temporary.replace(path)


def set_language(language: object) -> Language:
    global _current
    _current = as_language(language)
    return _current


def language() -> Language:
    return _current


def tr(key: str, **params: object) -> str:
    text = CATALOG[_current].get(key) or CATALOG["de"][key]
    return text.format(**params) if params else text
