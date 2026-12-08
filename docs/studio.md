# LearnOnTheRoad Studio

LearnOnTheRoad Studio is the local content pipeline. It runs in Python 3.12 (uv) on the PC on the same Wi-Fi as the phone ([ADR 002](adr/002-local-python-studio.md)). No server or cloud service is needed. The only exception is the AI model via the **GitHub Copilot SDK** (`github-copilot-sdk`), which uses the locally installed Copilot CLI and the user's GitHub login.

| Area | Implementation | Milestone |
|---|---|---|
| CLI | `learnontheroad-studio build <url>`, `learnontheroad-studio serve` | Scaffold M0 |
| URL allowlist (SSRF) | `learnontheroad_studio.allowlist`: only `https://learn.microsoft.com`, port 443, without credentials | M0 ✓ |
| Crawler | httpx, robots.txt, rate limit, Learn Catalog API + HTML fallback | M2 |
| AI | Copilot SDK, JSON-schema-validated, fake Copilot for tests | M2 |
| Visuals | Pillow renderer for visual JSON (no Mermaid CLI, no HTML) | M2 (prototype: `tools/sample`) |
| TTS | sherpa-onnx + Piper, offline; male/female voice per language (see [Voices](#voices)) | M2 (prototype: `tools/sample`) |
| MP3 | `lameenc` 24 kHz mono 64 kbit/s, `mutagen` ID3 chapters | M2 (prototype: `tools/sample`) |
| Signature | Ed25519 over the manifest | M2 |
| Pairing + API | HTTPS with self-signed certificate, QR code `carlearn://pair?host=&port=&fp=&token=`, fingerprint pinning in the app | M3 |

## Library API

CLI, HTTPS job and Hermes integration use the same synchronous API:

```python
from pathlib import Path
from learnontheroad_studio.pipeline import BuildResult, ProgressEvent, build_package
from learnontheroad_studio.language import detect_language

result = build_package(url, language="de", out_dir=Path("output"), progress=on_progress, cancel=stop_event)
```

`progress` is an optional `Callable[[ProgressEvent], None]`; the optional `cancel`
is a `threading.Event`. `ProgressEvent` provides `stage`, `progress` (0–100),
`message`, `completed` and `total`, plus `message_key` and `params`.
Errors and cancellation are reported as exceptions,
never as a successful result.

`chapter_parallelism=2` controls both chapter-writing and local audio/visual
generation (integer **2–5**, CLI `--chapter-parallelism 2`).
The phases run one after another; each has at most that many active chapters.
Each media worker owns its own Piper engine; higher values use more RAM and CPU,
so start with 2. Chapter/visual/cue order always follows the source, not completion
order. Progress counts finished chapters. A failure stops remaining work and
cancellation interrupts pending AI requests and stops media between speech segments
(an active native synthesis call must finish first). Only a complete package is
published; finished validated drafts and audio remain reusable in the cache.
Changing parallelism does not invalidate either cache.

`BuildResult` provides `package_path`, `sha256`, `title`, `language`,
`duration_ms` and `chapter_count`.
The backward-compatible optional keyword `model="auto"` sets the Copilot model ID;
CLI (`--model`) and the app selection pass it through unchanged.
`detect_language(url)` returns the language code of an explicit Learn locale
(e.g. `de` or `en`) or `None`. The course language is a separate choice per job
(CLI `--language`, API/job JSON `language`, app form) and is stored in the manifest.
If it is omitted, `default_course_language(url)` uses the source page language:
the Learn locale in the URL if it is supported, otherwise `en` (the Learn default).
For now, speech synthesis supports German and English; each has its own
pronunciation lexicon (`lexicon.de.yaml`, `lexicon.en.yaml`).
Foreign domains remain blocked by the allowlist. `SourceAdapter`
in `learnontheroad_studio.crawler` is the extension point for further vetted
source adapters; currently only Microsoft Learn is enabled.

### Progress texts and UI language

`stage` (`crawl`, `structure`, `media`, `completed`) and `message_key` are
stable keys for evaluation; `message` is pure display text. It is generated in
the UI language: keyword `ui_language="de"|"en"`, otherwise the environment variable
`CARLEARN_STUDIO_UI_LANGUAGE` (e.g. `en-US`), with German as default and fallback.
The CLI selects its message language with the global `--lang de|en`
(`build --ui-language` is an alias), then the environment variable, then the
operating-system locale, then German. `params` contains the placeholders (`completed`,
`total`, possibly `count`, `title`), so that clients can build their own translations.
From the end of the crawl, `params` additionally contains `course` (course title)
and `examCode`; `media.start` names the first chapter in `title`.
During parallel media production `media.chapter` leaves `title` empty until all
chapters are finished, because the completion count does not identify an active
chapter. Single-chapter courses keep their title throughout.
Fully voiced chapters are cached content-addressed under
`audio/`, so that resuming does not repeat TTS work.
Keys and texts are in `learnontheroad_studio/messages.py`; new
languages add a complete catalog there.

| `message_key` | English | German |
|---|---|---|
| `crawl.discovering` | Discovering Microsoft Learn units | Lerneinheiten auf Microsoft Learn werden ermittelt |
| `structure.discovered` | {count} units discovered | {count} Lerneinheiten gefunden |
| `structure.chapter` | Chapter {completed}/{total}: {title} | Kapitel {completed}/{total}: {title} |
| `media.start` | Synthesizing offline speech and rendering visuals | Sprache wird offline erzeugt, Visuals werden gerendert |
| `media.chapter` | Audio and visuals: chapter {completed}/{total} | Audio und Visuals: Kapitel {completed}/{total} |
| `completed` | Done: {title} | Fertig: {title} |

The HTTPS job status (`GET /jobs/<id>`) keeps `status`, `progress`,
`message` and `packageReady` and adds `stage` and
`messageKey` while running. Error messages from exceptions remain unchanged.

### Official title, exam code and renaming

```python
from learnontheroad_studio.pipeline import build_package, detect_course_identity, display_title, retitle_package

identity = detect_course_identity(url, "de")          # CourseIdentity(exam_code="GH-200", official_title="GitHub Actions")
result = build_package(url, "de", out, title="Actions kompakt", exam_code="GH-200")
renamed = retitle_package(result.package_path, title="Neuer Titel", exam_code="")  # "" removes the code
display_title(renamed.title, renamed.exam_code)       # "Neuer Titel" or "GH-200 · GitHub Actions"
```

- `detect_course_identity` loads only that one page (allowlist, robots.txt), without AI.
  Title from `<meta name="short_title">`, otherwise `h1`. The exam code only comes from
  certification pages with exactly one `examUid=exam.<CODE>` link; multiple exams
  or module/unit pages return `exam_code=None`.
- `build_package(..., title=None, exam_code=None)`: `None` uses the detected
  value, `exam_code=""` omits the code. Invalid values fail before the crawl.
- `retitle_package(path, *, title=None, exam_code=None, source_url=None)` changes a finished package
  (`source_url`: https only, ≤ 2048 characters, sets `originalUrl`; `""` removes it)
  without new production: signature check with the local Studio key (foreign packages
  are rejected), re-render the cover, re-hash and re-sign the manifest, replace atomically.
- `BuildResult` additionally contains `exam_code` and `official_title`; progress
  `params` contain `course` (course title) and `examCode` (`""` without a code).
- CLI: `learnontheroad-studio build URL --title "…" --exam-code GH-200` and
  `learnontheroad-studio retitle kurs.clpkg --title "…" --exam-code "" --source-url "https://…"`.
- `build_package(..., instructions="Fokus auf Prüfungsfragen")` or CLI
  `--instructions "…"`: optional authoring notes (max. 2000 characters, no markup,
  no `<<<`/`>>>`). They go as a separate, delimited `USER_GUIDANCE` block after the
  source blocks into every chapter prompt; the prompt explains that they never override system rules, schema
  and security boundaries. The system prompt stays unchanged. Notes
  only go into the draft cache key if they are set: identical notes
  keep using the cache, changed ones regenerate the chapters, and runs without notes keep
  their previous drafts. The manifest stores them as `authoringNotes`.
- Every package stores the entered URL unchanged as `originalUrl`;
  `BuildResult` contains `original_url` and `authoring_notes`.
- `build_package(..., voice="female")` or CLI `--voice female|male` selects the
  narrator voice. Omitting it keeps the original default voice of the course
  language, so older jobs and resumes keep their voice. The manifest records the
  voice as `voice`, `BuildResult.voice` contains the gender.

### Voices

All voices are Piper models from the sherpa-onnx `tts-models` release, pinned by
SHA-256 and verified once (verification stamp) like the default voice. They are
downloaded on first use into the Studio voice cache. Chapter audio is cached per
voice, so switching voices never reuses audio from another voice.

| Language | Gender | Voice | License |
|---|---|---|---|
| de | male (default) | `de_DE-thorsten-high` | CC0 (Thorsten Müller) |
| de | female | `de_DE-kerstin-low` | CC0 ([rhasspy/dataset-voice-kerstin](https://huggingface.co/datasets/rhasspy/dataset-voice-kerstin)) |
| en | female (default) | `en_US-lessac-high` | Blizzard 2013 Lessac license ([terms](https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html)) |
| en | male | `en_US-norman-medium` | Public domain (LibriVox recordings by Bryce Beattie) |

Kerstin is a 16 kHz `low` model; Studio resamples it like all voices for the MP3.

### Scope of a Learn URL

A unit URL (`/training/modules/<modul>/<unit>/`) processes only
that unit as one chapter, even if it links to other units or certifications.
A module URL (`/training/modules/<modul>/`) processes its directly
linked units in their order. Neither variant needs a
Catalog query, and neither widens the job to a certification page.
Certification URLs still use Catalog/HTML capture for the complete
learning scope. Invalid, empty or unreachable sources fail explicitly;
there is no fallback to a complete certification course.

### Long learning units

Units with up to 18,000 characters of cleaned text are processed unchanged as one chapter;
existing drafts in the cache remain valid. Longer units (e.g. two
units in the GitHub Actions certification with about 21,000 and 23,000 characters) no longer abort with
"Learn unit exceeds 18000 characters". The crawler splits them losslessly into parts of at most 12,000 characters:

1. first at headings,
2. for sections that are too large, at paragraphs, list items or table rows,
3. only after that at sentence or word boundaries.

Nothing is truncated: the word sequence of all parts must exactly match the
original text, otherwise the run fails explicitly. Each part
becomes its own chapter ("Titel (Teil 1/2)" or "(Part 1/2)") with its own
segments, cues and visuals; the source URL stays the same. The prompt tells the
AI which part it is and forbids repeating earlier parts. The chapters stay together in
original order (also when weighting by skills). The package limit
of 100 chapters still applies.

## Development

```powershell
cd studio
uv sync
uv run learnontheroad-studio --help
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```

CI (`studio-ci.yml`) runs these checks on Windows, Linux and macOS. Tests run **without network and without real AI**: Copilot is replaced by a fake, Learn pages by fixtures. The coverage threshold is 80 %.

The offline TTS explicitly uses `sherpa-onnx==1.12.40`: version 2
removed the built-in Piper/espeak frontend. An unvetted update
would produce empty audio; Studio rejects incompatible runtimes.
The German and English default archives are verified against hard-coded
upstream SHA-256 digests. `media.load_voice(cache, language, model=...)`
alternatively accepts a `VoiceModel` configuration with an explicit digest.
Each package build has its own voice instance; file locks coordinate the
shared download/extraction cache, also across process boundaries.

Studio assigns modules based on the weighted "Skills measured" headings
(title words are weighted more heavily than running text) and prioritizes more
heavily weighted areas. The unit order within a module is preserved.
The assignment is a heuristic, not an official Microsoft exam mapping;
the complete study guide additionally remains part of the AI context.

## Pairing

1. On first start, `learnontheroad-studio serve` creates a self-signed TLS certificate and an Ed25519 key (under `%LOCALAPPDATA%\carlearn\`) and shows a QR code.
2. The QR code contains host, port, the SHA-256 fingerprint of the DER certificate bytes and a one-time pairing token. The app parses it with `core:studio/PairingPayload`.
3. `GET /pair` checks the one-time token and returns `{publicKey, token}`. The new
   job token replaces the QR token. The app pins the fingerprint and stores
   the job token with the Android Keystore. Every later job uses it
   as the bearer token.
4. The firewall rule applies only to the private network profile.

### Pairing in the app

- **Scan QR code** ("QR-Code scannen") on the Studio screen opens the Google Code Scanner
  (`play-services-code-scanner`, ML Kit module `barcode_ui`). It needs no
  camera permission, and the app receives only the text that was read. A valid
  `carlearn://pair?...` code pairs immediately and loads the model list. No
  further tap is needed.
- A **deep link** `carlearn://pair?...` (e.g. from the camera app) also pairs
  directly. If a Studio is already paired, the app first asks for confirmation, showing the host and the
  short form of the fingerprint (`AB12 CD34 … 9F0E 1A2B`), because the existing pairing
  will be replaced.
- **Paste code manually** ("Code manuell einfügen") remains as a fallback for devices without Play services.
- `PairingScan.interpret` rejects foreign, empty or overlong codes (> 2048 characters)
  with a uniform German message. `PairingScan.pairingError` explains
  an expired or already used token (HTTP 400/401/403/410), a missing shared
  Wi-Fi (connection error or timeout) and a mismatching certificate. This applies
  only to `/pair`; for later jobs, `StudioWorker` reports HTTP 401/403 as
  "Studio access denied. Please pair again." ("Studio-Zugang abgelehnt. Bitte neu koppeln.")
- Security remains unchanged: fingerprint pinning, one-time token, and
  neither the token nor the raw content of the scan is logged.
- Verified on a Pixel over Wi-Fi (12/2026):
  - With `learnontheroad-studio serve`: pairing via deep link and subsequent loading of the model list.
  - With the PC app's `PairingServer` (branch `harrybin-carlearn-pc-app`): the URI was decoded from the PC app's QR image and passed via deep link. This was followed by confirmation, `paired: true` on the PC and the model list.
  - Not verified: physically photographing a QR code on a monitor with the camera.

### Course creation target in the app

The **Create course** ("Kurs erstellen") button in the library opens a target chooser:
**PC (LearnOnTheRoad Studio)**, **Hermes (NAS)** or **Open file…** ("Datei öffnen …"). Each card
shows the connection status. The PC pairing and the Hermes connection are stored
separately; switching does not delete the other. On the PC screen,
**Delegate to Hermes (NAS) instead** ("Stattdessen an Hermes (NAS) delegieren") leads to
Hermes with the URL prefilled. Both paths offer the **Authoring notes** ("Hinweise zur Erstellung") field.

### Receiving courses from the PC (outbox)

As long as the app is in the foreground and paired, it polls
`GET /outbox` every 5 s (see [desktop.md](desktop.md#https-schnittstelle)). Each
new package is downloaded as a separate WorkManager job (`outbox-<sha256>`, KEEP).
After that, the app checks size and SHA-256, verifies the Ed25519 signature
with the paired key, imports the package and confirms with
`POST /outbox/<id>/received`. The app checks the list entries strictly: id with
32 hex characters, sha256 with 64 hex characters, size up to 1 GiB, at most 100
entries. HTTP 401/403 means "pair again", a connection error means "PC sharing off or
different Wi-Fi", 404 means "Studio without outbox" (`learnontheroad-studio serve`).
Transfers continue in WorkManager even if you leave the screen.
Verified on the Pixel against the PC app's `PairingServer`: pair →
outbox → download → import → `received` → outbox empty → playback with visuals.

By default, Studio binds only to `127.0.0.1`. For the phone, `--host` must be a
specific private IPv4 address of the PC (not `0.0.0.0`). Default port: 8765.
`CARLEARN_STUDIO_HOME` can override the private data folder.

## HTTPS API

All endpoints require `Authorization: Bearer <token>`.
`POST /jobs` accepts `{url, language}` (`language`: `de` or `en`) and returns
HTTP 202 with `{id, status, progress, message, packageReady}`. Optional fields
`title` and `examCode` override the detected title or code (`""` removes
the code); they are included in the idempotency digest. Finished jobs additionally return
`title`, `examCode` and `originalUrl`; `POST /preview` returns `examCode` and
`officialTitle`. The optional field `instructions` (authoring notes, max. 2000
characters) is only included in the idempotency digest if it is non-empty.
The server binds its port exclusively (`SO_EXCLUSIVEADDRUSE` on Windows); a
second Studio on the same port fails with a clear message instead of
silently sharing requests.
HTTP progress is in `[0, 1]`; library `ProgressEvent.progress`,
by contrast, is in `[0, 100]`. Optional `model` sets the Copilot model ID.
An `Idempotency-Key` header prevents duplicate AI jobs on network
or WorkManager retries, even after a Studio restart.
`GET /jobs/<id>` returns the same status; states are `queued`, `running`,
`completed` and `failed`. `GET /jobs/<id>/package` returns the finished `.clpkg`.
`GET /models` returns `{models: [{id, name}]}` from the real Copilot SDK.
`POST /preview` accepts `{url, language}` and, before the actual
job, returns title, language, chapter count, units, skills measured and an explicitly
estimated listening time. Because of the crawl rate limit, the preview may take several
minutes; it does not yet create an AI job.
Jobs run serially, with at most three waiting/running at the same time.
Status and packages are kept locally; jobs interrupted by a restart
are explicitly marked as failed.

## Visual palette

New Studio visuals use logo blue `#27BBED`, anthracite `#06080E` /
`#1A1B24` and white. Existing packages and their audio remain unchanged;
the palette is applied on the next render.

Font: Atkinson Hyperlegible (`atkinson_hyperlegible_regular.ttf`,
`atkinson_hyperlegible_bold.ttf`). If `CARLEARN_STUDIO_FONT_DIR` is set and
the file is there, that directory takes precedence (e.g. for a
PyInstaller package). Otherwise, the renderer looks in
`core/designsystem/src/main/res/font/` in the repo. If both are missing, it uses
Pillow's default font and writes a warning to the log.

Text layout: line wrapping measures with the same font (bold/regular) that is
used for drawing and keeps 20 px padding. If the text does not fit, the
font is reduced step by step down to a minimum per element (driving visual
and cover: 56 → 40 px); only after that is it truncated with "…" and a warning is logged.

Every Studio package contains a course cover `visuals/cover.png` (512×512,
"LearnOnTheRoad" plus a course title of at most 6 words). Android Auto shows it before
the first cue.

## Windows TTS

On Windows, Studio explicitly loads the ONNX Runtime DLL from the
installed Python package before Sherpa. An older `onnxruntime.dll` on `PATH` must not replace it,
since otherwise the native TTS phase crashes. The additional
Python runtime dependency is limited to Windows.

## Packaged EXE (PyInstaller)

PyInstaller does not collect data files automatically. `release-studio.yml` therefore bundles
`lexicon.de.yaml` and `lexicon.en.yaml` explicitly via
`--add-data "src/learnontheroad_studio/lexicon.<lang>.yaml:learnontheroad_studio"`. Without a
lexicon, every course in that language aborts in the TTS phase. Anyone embedding Studio
themselves (e.g. the PC app) must ship the same files under `learnontheroad_studio/`.

`learnontheroad-studio selfcheck` checks the bundled resources and prints
`{"version": …, "lexiconEntries": …, "lexicons": {"de": …, "en": …}}`; if a lexicon is missing, it exits with
exit code 1. The release workflow runs the check against the built EXE.
Verified locally: without `--add-data` exit 1 (`_MEI…\learnontheroad_studio\lexicon.de.yaml`
missing), with `--add-data` exit 0 with 13 entries.

## Explicit ADB integration test

`LiveStudioInstrumentation` is a manual, non-interactive test on the
connected phone. It uses the same production clients and checks
fingerprint pinning, Android Keystore persistence, preview, a real
idempotent creation job, download, signed import and two changing
media session artworks during real playback. It does not replace a
visual phone/DHU test or a check of the WorkManager notification.
The real job can take more than two hours on this CPU; the
explicit live test waits up to four hours.

After starting Studio on `127.0.0.1:8765` (separate terminal) and building the
APK/test APK:

```powershell
adb reverse tcp:8765 tcp:8765
adb install -r app\build\outputs\apk\debug\app-debug.apk
adb install -r -t app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
Get-Content "$env:LOCALAPPDATA\carlearn\pairing.uri" -Raw |
    adb shell run-as harrybin.carlearn tee files/live-pairing.txt | Out-Null
adb shell am instrument -e language de -e url "https://learn.microsoft.com/de-de/credentials/certifications/ai-business-professional/" harrybin.carlearn.test/de.harrybin.carlearn.LiveStudioInstrumentation
```

The one-time token is not in the command arguments and is not committed.
The test removes its private hand-over file and its temporary download.
It runs independently of the ADB wait connection. On completion, the
atomically stored result is in `files/live-result.json` in the private app directory;
`code: 0` means success:

```powershell
adb shell run-as harrybin.carlearn cat files/live-result.json
```

With `-e jobId <id>`, the technical import/playback part can be resumed after an
interrupted test with the already stored pairing,
without creating a second AI job.

## Real AB-730 verification (07.12.2026)

The German certification URL was processed with the signed-in real Copilot SDK and
local Piper/LAME. The first CLI run produced 55 chapters,
62 visuals and 176.9 minutes of audio (89,924,337 bytes; SHA-256
`81f0ad5fe45ea3c3639f8f2fb7cc9dc5e757008cc4914350eaef4439873dca5f`).

A separate run, requested from the Pixel 9 Pro via the production HTTPS client,
produced 55 chapters, 61 visuals and 151.8 minutes of audio
(77,557,985 bytes; SHA-256
`48bb82e7cddc26949ff25aabf575649c87211f3914a0cff41f0e31220e10474a`).
The differences are two independent real AI outputs, not lost
chapters. Before the media phase of this second run, a Windows DLL conflict
and a test time limit that was too short were fixed; validated chapter drafts were
reused, and no additional AI jobs were created for this.

The independent package check confirmed the Ed25519 signature, all file hashes
including cues, valid cue time ranges, all MP3s at 24 kHz/mono/64 kbit/s
and both PNG resolutions. The second package uses the new visual palette.
The native ADB instrumentation ended with a persistent `code: 0` and confirmed
fingerprint rejection with a wrong pin, keystore persistence, models/preview,
idempotent job creation, download, signed import of all 55 chapters,
real playback and two different media session artwork URIs matching the
current cue position.

Studio: Ruff, format check, mypy and 122 tests with 89.49 % coverage passed;
wheel built. Android: `ktlintCheck`, `lintDebug`, `testDebugUnitTest`, `test`,
`koverVerify`, `assembleDebug` and the AndroidTest APK passed. The final
harness adjustments were checked again with ktlint and the AndroidTest APK build.

**Not yet verified:** interactive pairing/WorkManager/notification UX,
Wi-Fi transport (the test used USB reverse), visual phone check and DHU with
this real package. No phone/DHU screenshots were taken for this.
The earlier DHU check in [android-auto.md](android-auto.md) concerns the
foundation sample package, not these generated packages. Listening sample, real
visuals, technical device evidence and a short report are in the session storage;
the complete packages exceed the 64 MiB attachment limit.
