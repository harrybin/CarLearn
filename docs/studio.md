# CarLearn Studio

CarLearn Studio ist die lokale Content-Pipeline. Sie läuft in Python 3.12 (uv) auf dem PC im selben WLAN wie das Handy ([ADR 002](adr/002-local-python-studio.md)). Ein Server oder Cloud-Dienst ist nicht nötig. Einzige Ausnahme ist das KI-Modell über das **GitHub Copilot SDK** (`github-copilot-sdk`), das die lokal installierte Copilot CLI und das GitHub-Login des Nutzers verwendet.

| Bereich | Umsetzung | Meilenstein |
|---|---|---|
| CLI | `carlearn-studio build <url>`, `carlearn-studio serve` | Gerüst M0 |
| URL-Allowlist (SSRF) | `carlearn_studio.allowlist`: nur `https://learn.microsoft.com`, Port 443, ohne Credentials | M0 ✓ |
| Crawler | httpx, robots.txt, Rate-Limit, Learn Catalog API + HTML-Fallback | M2 |
| KI | Copilot SDK, JSON-Schema-validiert, Fake-Copilot für Tests | M2 |
| Visuals | Pillow-Renderer für Visual-JSON (kein Mermaid-CLI, kein HTML) | M2 (Prototyp: `tools/sample`) |
| TTS | sherpa-onnx + Piper `de_DE-thorsten-high` (CC0), offline | M2 (Prototyp: `tools/sample`) |
| MP3 | `lameenc` 24 kHz mono 64 kbit/s, `mutagen` ID3-Kapitel | M2 (Prototyp: `tools/sample`) |
| Signatur | Ed25519 über das Manifest | M2 |
| Pairing + API | HTTPS mit selbst-signiertem Zertifikat, QR-Code `carlearn://pair?host=&port=&fp=&token=`, Fingerprint-Pinning in der App | M3 |

## Bibliotheks-API

CLI, HTTPS-Auftrag und Hermes-Integration verwenden dieselbe synchrone API:

```python
from pathlib import Path
from carlearn_studio.pipeline import BuildResult, ProgressEvent, build_package
from carlearn_studio.language import detect_language

result = build_package(url, language="de", out_dir=Path("output"), progress=on_progress, cancel=stop_event)
```

`progress` ist optional `Callable[[ProgressEvent], None]`; das optionale `cancel`
ist ein `threading.Event`. `ProgressEvent` liefert `stage`, `progress` (0–100),
`message`, `completed` und `total`, zusätzlich `message_key` und `params`.
Fehler und Abbruch werden als Exceptions
gemeldet, niemals als erfolgreiches Ergebnis.

`BuildResult` liefert `package_path`, `sha256`, `title`, `language`,
`duration_ms` und `chapter_count`.
Das rückwärtskompatible optionale Keyword `model="auto"` legt die Copilot-Modell-ID
fest; CLI (`--model`) und App-Auswahl reichen diese unverändert weiter.
`detect_language(url)` liefert den Sprachcode eines expliziten Learn-Locales
(z. B. `de` oder `en`) oder `None`; eine unbekannte Sprache muss beim Auftrag
ausgewählt werden. Zunächst unterstützt die Sprachsynthese Deutsch und Englisch.
Fremde Domains sind weiterhin durch die Allowlist gesperrt. `SourceAdapter`
in `carlearn_studio.crawler` ist der Erweiterungspunkt für weitere geprüfte
Quellenadapter; derzeit ist ausschließlich Microsoft Learn freigegeben.

### Fortschrittstexte und UI-Sprache

`stage` (`crawl`, `structure`, `media`, `completed`) und `message_key` sind
stabile Schlüssel für Auswertungen; `message` ist reiner Anzeigetext. Er wird in
der UI-Sprache erzeugt: Keyword `ui_language="de"|"en"`, CLI `--ui-language`,
sonst Umgebungsvariable `CARLEARN_STUDIO_UI_LANGUAGE` (z. B. `en-US`),
Standard und Rückfall Deutsch. `params` enthält die Platzhalter (`completed`,
`total`, ggf. `count`, `title`), damit Clients eigene Übersetzungen bilden
können. Ab dem Ende des Crawls enthält `params` zusätzlich `course` (Kurstitel);
`media.start` und `media.chapter` tragen in `title` das Kapitel, das gerade
vertont wird (nach dem letzten Kapitel dessen Titel). Schlüssel und Texte stehen in `carlearn_studio/messages.py`; neue
Sprachen ergänzen dort einen vollständigen Katalog.

| `message_key` | Deutsch |
|---|---|
| `crawl.discovering` | Lerneinheiten auf Microsoft Learn werden ermittelt |
| `structure.discovered` | {count} Lerneinheiten gefunden |
| `structure.chapter` | Kapitel {completed}/{total}: {title} |
| `media.start` | Sprache wird offline erzeugt, Visuals werden gerendert |
| `media.chapter` | Audio und Visuals: Kapitel {completed}/{total} |
| `completed` | Fertig: {title} |

Der HTTPS-Auftragsstatus (`GET /jobs/<id>`) behält `status`, `progress`,
`message` und `packageReady` und ergänzt während des Laufs `stage` und
`messageKey`. Fehlermeldungen aus Exceptions bleiben unverändert.

### Offizieller Titel, Prüfungscode und Umbenennen

```python
from carlearn_studio.pipeline import build_package, detect_course_identity, display_title, retitle_package

identity = detect_course_identity(url, "de")          # CourseIdentity(exam_code="GH-200", official_title="GitHub Actions")
result = build_package(url, "de", out, title="Actions kompakt", exam_code="GH-200")
renamed = retitle_package(result.package_path, title="Neuer Titel", exam_code="")  # "" entfernt den Code
display_title(renamed.title, renamed.exam_code)       # "Neuer Titel" bzw. "GH-200 · GitHub Actions"
```

- `detect_course_identity` lädt nur die eine Seite (Allowlist, robots.txt), ohne KI.
  Titel aus `<meta name="short_title">`, sonst `h1`. Der Prüfungscode kommt nur von
  Zertifizierungsseiten mit genau einem `examUid=exam.<CODE>`-Link; mehrere Prüfungen
  oder Modul-/Unit-Seiten liefern `exam_code=None`.
- `build_package(..., title=None, exam_code=None)`: `None` übernimmt den erkannten
  Wert, `exam_code=""` lässt den Code weg. Ungültige Werte schlagen vor dem Crawl fehl.
- `retitle_package(path, *, title=None, exam_code=None, source_url=None)` ändert ein fertiges Paket
  (`source_url`: nur https, ≤ 2048 Zeichen, setzt `originalUrl`; `""` entfernt sie)
  ohne neue Produktion: Signaturprüfung mit dem lokalen Studio-Schlüssel (fremde Pakete
  werden abgelehnt), Cover neu rendern, Manifest neu hashen und signieren, atomar ersetzen.
- `BuildResult` enthält zusätzlich `exam_code` und `official_title`; Fortschritts-
  `params` enthalten `course` (Kurstitel) und `examCode` (`""` ohne Code).
- CLI: `carlearn-studio build URL --title "…" --exam-code GH-200` und
  `carlearn-studio retitle kurs.clpkg --title "…" --exam-code "" --source-url "https://…"`.
- `build_package(..., instructions="Fokus auf Prüfungsfragen")` bzw. CLI
  `--instructions "…"`: optionale Erstellungshinweise (max. 2000 Zeichen, kein Markup,
  keine `<<<`/`>>>`). Sie gehen als eigener, abgegrenzter `USER_GUIDANCE`-Block nach den
  Quellblöcken in jeden Kapitel-Prompt; der Prompt erklärt, dass sie Systemregeln, Schema
  und Sicherheitsgrenzen nie übersteuern. Der System-Prompt bleibt unverändert. Hinweise
  gehen nur dann in den Draft-Cache-Schlüssel ein, wenn sie gesetzt sind: Gleiche Hinweise
  nutzen den Cache weiter, geänderte erzeugen die Kapitel neu, Läufe ohne Hinweise behalten
  ihre bisherigen Drafts. Das Manifest speichert sie als `authoringNotes`.
- Jedes Paket speichert die eingegebene URL unverändert als `originalUrl`;
  `BuildResult` enthält `original_url` und `authoring_notes`.

### Umfang einer Learn-URL

Eine Unit-URL (`/training/modules/<modul>/<unit>/`) verarbeitet ausschließlich
diese Unit als ein Kapitel, auch wenn sie auf andere Units oder Zertifikate
verlinkt. Eine Modul-URL (`/training/modules/<modul>/`) verarbeitet dessen direkt
verlinkte Units in ihrer Reihenfolge. Beide Varianten benötigen keine
Catalog-Abfrage und weiten den Auftrag nicht auf eine Zertifikatsseite aus.
Zertifikats-URLs verwenden weiterhin Catalog-/HTML-Erfassung für den vollständigen
Lernumfang. Ungültige, leere oder nicht erreichbare Quellen schlagen ausdrücklich
fehl; es gibt keinen Rückfall auf einen kompletten Zertifikatskurs.

### Lange Lerneinheiten

Units mit bis zu 18 000 Zeichen bereinigtem Text werden unverändert als ein Kapitel
verarbeitet, vorhandene Entwürfe im Cache bleiben gültig. Längere Units (z. B. zwei
Units im GitHub-Actions-Zertifikat mit rund 21 000 und 23 000 Zeichen) brechen nicht mehr mit
„Learn unit exceeds 18000 characters“ ab. Der Crawler teilt sie verlustfrei in Teile von höchstens 12 000 Zeichen:

1. zuerst an Überschriften,
2. bei zu großen Abschnitten an Absätzen, Listenpunkten oder Tabellenzeilen,
3. erst danach an Satz- bzw. Wortgrenzen.

Es wird nichts abgeschnitten: Die Wortfolge aller Teile muss exakt dem
Originaltext entsprechen, sonst schlägt der Lauf ausdrücklich fehl. Jeder Teil
wird ein eigenes Kapitel („Titel (Teil 1/2)“ bzw. „(Part 1/2)“) mit eigenen
Segmenten, Cues und Visuals; die Quell-URL bleibt dieselbe. Der Prompt nennt der
KI den Teil und verbietet Wiederholungen früherer Teile. Die Kapitel bleiben in
Originalreihenfolge zusammen (auch bei Gewichtung nach Skills). Das Paketlimit
von 100 Kapiteln gilt weiterhin.

## Entwicklung

```powershell
cd studio
uv sync
uv run carlearn-studio --help
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```

Die CI (`studio-ci.yml`) führt diese Prüfungen unter Windows, Linux und macOS aus. Tests laufen **ohne Netz und ohne echte KI**: Copilot wird durch einen Fake ersetzt, Learn-Seiten durch Fixtures. Die Coverage-Schwelle liegt bei 80 %.

Die Offline-TTS verwendet ausdrücklich `sherpa-onnx==1.12.40`: In Version 2
wurde das integrierte Piper/espeak-Frontend entfernt. Ein ungeprüftes Update
würde leeres Audio erzeugen; Studio lehnt inkompatible Runtimes ab.
Die deutschen und englischen Standardarchive werden gegen fest hinterlegte
upstream SHA-256-Digests geprüft. `media.load_voice(cache, language, model=...)`
akzeptiert alternativ eine `VoiceModel`-Konfiguration mit explizitem Digest.
Jeder Paketbau besitzt eine eigene Voice-Instanz; Dateisperren koordinieren den
gemeinsamen Download-/Extraktionscache auch über Prozessgrenzen hinweg.

Studio ordnet Module anhand der gewichteten Skills-measured-Überschriften zu
(Titelwörter werden stärker als Fließtext gewichtet) und priorisiert höher
gewichtete Bereiche. Die Unit-Reihenfolge innerhalb eines Moduls bleibt erhalten.
Die Zuordnung ist eine Heuristik, keine offizielle Microsoft-Prüfungszuordnung;
der vollständige Studienleitfaden bleibt zusätzlich Teil des KI-Kontexts.

## Pairing

1. `carlearn-studio serve` erzeugt beim ersten Start ein selbst-signiertes TLS-Zertifikat und einen Ed25519-Schlüssel (unter `%LOCALAPPDATA%\carlearn\`) und zeigt einen QR-Code an.
2. Der QR-Code enthält Host, Port, den SHA-256-Fingerprint der DER-Zertifikatsbytes und ein Einmal-Pairing-Token. Die App parst ihn mit `core:studio/PairingPayload`.
3. `GET /pair` prüft das Einmal-Token und liefert `{publicKey, token}`. Das neue
   Auftragstoken ersetzt das QR-Token. Die App pinnt den Fingerprint und speichert
   das Auftragstoken mit dem Android Keystore. Jeder spätere Auftrag nutzt es
   als Bearer-Token.
4. Die Firewall-Freigabe gilt nur für das private Netzwerkprofil.

Studio bindet standardmäßig nur `127.0.0.1`. Für das Handy muss `--host` eine
konkrete private IPv4-Adresse des PCs sein (kein `0.0.0.0`). Standardport: 8765.
`CARLEARN_STUDIO_HOME` kann den privaten Datenordner überschreiben.

## HTTPS-API

Alle Endpunkte benötigen `Authorization: Bearer <token>`.
`POST /jobs` nimmt `{url, language}` an (`language`: `de` oder `en`) und liefert
HTTP 202 mit `{id, status, progress, message, packageReady}`. Optionale Felder
`title` und `examCode` überschreiben den erkannten Titel bzw. Code (`""` entfernt
den Code); sie gehen in den Idempotenz-Digest ein. Fertige Aufträge liefern
zusätzlich `title`, `examCode` und `originalUrl`; `POST /preview` liefert `examCode` und
`officialTitle`. Das optionale Feld `instructions` (Erstellungshinweise, max. 2000
Zeichen) geht nur bei nicht leerem Wert in den Idempotenz-Digest ein.
Der Server bindet seinen Port exklusiv (`SO_EXCLUSIVEADDRUSE` unter Windows); ein
zweites Studio auf demselben Port schlägt mit einer klaren Meldung fehl, statt
Anfragen still zu teilen.
Der HTTP-Fortschritt liegt in `[0, 1]`; Bibliotheks-`ProgressEvent.progress`
liegt dagegen in `[0, 100]`. Optionales `model` bestimmt die Copilot-Modell-ID.
Ein `Idempotency-Key`-Header verhindert doppelte KI-Aufträge bei Netzwerk-
oder WorkManager-Wiederholungen, auch nach einem Studio-Neustart.
`GET /jobs/<id>` liefert denselben Status; Zustände sind `queued`, `running`,
`completed` und `failed`. `GET /jobs/<id>/package` liefert das fertige `.clpkg`.
`GET /models` liefert `{models: [{id, name}]}` aus dem echten Copilot SDK.
`POST /preview` nimmt `{url, language}` an und liefert vor dem eigentlichen
Auftrag Titel, Sprache, Kapitelzahl, Units, Skills measured und eine ausdrücklich
geschätzte Hördauer. Wegen des Crawl-Rate-Limits kann die Vorschau mehrere
Minuten benötigen; sie erzeugt noch keinen KI-Auftrag.
Aufträge laufen seriell, höchstens drei gleichzeitig wartend/laufend.
Status und Pakete bleiben lokal erhalten; nach einem Neustart unterbrochene
Aufträge werden ausdrücklich als fehlgeschlagen markiert.

## Visual-Palette

Neue Studio-Visuals verwenden Logo-Blau `#27BBED`, Anthrazit `#06080E` /
`#1A1B24` und Weiß. Bestehende Pakete und ihr Audio bleiben unverändert;
die Palette wird beim nächsten Rendern angewendet.

Schrift: Atkinson Hyperlegible (`atkinson_hyperlegible_regular.ttf`,
`atkinson_hyperlegible_bold.ttf`). Ist `CARLEARN_STUDIO_FONT_DIR` gesetzt und
liegt die Datei dort, hat dieses Verzeichnis Vorrang (z. B. für ein
PyInstaller-Paket). Sonst sucht der Renderer in
`core/designsystem/src/main/res/font/` im Repo. Fehlt beides, nutzt er
Pillows Standardschrift und schreibt eine Warnung ins Log.

Textlayout: Der Umbruch misst mit derselben Schrift (fett/normal), mit der
gezeichnet wird, und hält 20 px Innenabstand. Passt der Text nicht, wird die
Schrift schrittweise bis zu einem Minimum je Element verkleinert (Fahr-Visual
und Cover: 56 → 40 px); erst danach wird mit „…“ gekürzt und gewarnt.

Jedes Studio-Paket enthält ein Kurscover `visuals/cover.png` (512×512,
„CarLearn“ plus Kurstitel mit höchstens 6 Wörtern). Android Auto zeigt es vor
dem ersten Cue.

## Windows-TTS

Unter Windows lädt Studio vor Sherpa gezielt die ONNX-Runtime-DLL aus dem
installierten Python-Paket. Ein älteres `onnxruntime.dll` auf `PATH` darf diese
nicht ersetzen, da sonst die native TTS-Phase abstürzt. Die zusätzliche
Python-Runtime-Abhängigkeit ist auf Windows begrenzt.

## Gepackte EXE (PyInstaller)

PyInstaller sammelt keine Datendateien automatisch. `release-studio.yml` bündelt
deshalb `lexicon.de.yaml` ausdrücklich per
`--add-data "src/carlearn_studio/lexicon.de.yaml:carlearn_studio"`. Ohne das
Lexikon bricht jeder deutsche Kurs in der TTS-Phase ab. Wer Studio selbst
einbettet (z. B. die PC-App), muss dieselbe Datei unter `carlearn_studio/`
mitliefern.

`carlearn-studio selfcheck` prüft die gebündelten Ressourcen und gibt
`{"version": …, "lexiconEntries": …}` aus; fehlt das Lexikon, endet es mit
Exit-Code 1. Der Release-Workflow führt den Check gegen die gebaute EXE aus.
Lokal nachgewiesen: ohne `--add-data` Exit 1 (`_MEI…\carlearn_studio\lexicon.de.yaml`
fehlt), mit `--add-data` Exit 0 mit 13 Einträgen.

## Expliziter ADB-Integrationstest

`LiveStudioInstrumentation` ist ein manueller, nicht interaktiver Test auf dem
angeschlossenen Handy. Er nutzt dieselben produktiven Clients und prüft
Fingerprint-Pinning, Android-Keystore-Persistenz, Vorschau, einen echten
idempotenten Erstellungsauftrag, Download, signierten Import und zwei wechselnde
Media-Session-Artworks während echter Wiedergabe. Er ist kein Ersatz für einen
visuellen Handy-/DHU-Test oder eine Prüfung der WorkManager-Benachrichtigung.
Der echte Auftrag kann auf dieser CPU länger als zwei Stunden dauern; der
explizite Live-Test wartet bis zu vier Stunden.

Nach dem Start von Studio auf `127.0.0.1:8765` (separates Terminal) und dem
APK-/Test-APK-Bau:

```powershell
adb reverse tcp:8765 tcp:8765
adb install -r app\build\outputs\apk\debug\app-debug.apk
adb install -r -t app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
Get-Content "$env:LOCALAPPDATA\carlearn\pairing.uri" -Raw |
    adb shell run-as de.harrybin.carlearn tee files/live-pairing.txt | Out-Null
adb shell am instrument -e language de -e url "https://learn.microsoft.com/de-de/credentials/certifications/ai-business-professional/" de.harrybin.carlearn.test/de.harrybin.carlearn.LiveStudioInstrumentation
```

Das Einmal-Token steht nicht in den Kommandoargumenten und wird nicht committed.
Der Test entfernt seine private Übergabedatei und seinen temporären Download.
Er läuft unabhängig von der ADB-Warteverbindung. Nach Abschluss steht das
atomar gespeicherte Ergebnis in `files/live-result.json` im privaten App-Verzeichnis;
`code: 0` bedeutet Erfolg:

```powershell
adb shell run-as de.harrybin.carlearn cat files/live-result.json
```

Mit `-e jobId <id>` kann der technische Import-/Playback-Teil nach einem
unterbrochenen Test mit der bereits gespeicherten Paarung fortgesetzt werden,
ohne einen zweiten KI-Auftrag zu erzeugen.
