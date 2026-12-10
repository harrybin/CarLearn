# LearnOnTheRoad Studio - Windows PC app

The PC app turns Microsoft Learn content into signed audio courses with MP3,
visuals and timestamps. The React interface uses the existing Python pipeline
directly; TTS and MP3 encoding run on the PC. Only text generation uses GitHub
Copilot. The decision is recorded in [ADR 005](adr/005-windows-desktop.md).

## Screenshots

These captures render the built Windows Studio interface headlessly with
isolated documentation data. The progress and completed-course states are
illustrative, not a live production. No credentials, personal library or
Copilot calls were used.

### Create a course

The form includes the course language, **Parallel chapters** (2 by default),
exam code, title and optional authoring notes.

<img src="images/studio-create.png" alt="LearnOnTheRoad Studio creation form including Parallel chapters" width="900">

### Follow production

The production card and sidebar show the current phase, chapter and progress.

<img src="images/studio-progress.png" alt="Illustrative Studio production at 64 percent during Audio and visuals" width="900">

### Find the finished course

The library offers **Send to phone**, **Rename** and **Listen** for completed
courses.

<img src="images/studio-library.png" alt="Studio library with the completed AB-730 example course" width="900">

In **Listen**, the chapter list starts collapsed. **Show chapters** / **Hide
chapters** toggles the list with the mouse, Enter or Space. The current chapter,
visual and playback controls remain available while the list is hidden.

## Installation: Windows setup

1. Download **LearnOnTheRoad-Studio-Setup-&lt;version&gt;-windows-x64.exe** (Intel/AMD) or
   **LearnOnTheRoad-Studio-Setup-&lt;version&gt;-windows-arm64.exe** (Windows 11 on ARM) from a stable
   [GitHub release](https://github.com/harrybin/LearnOnTheRoad/releases)
   (releases up to v0.1.6 used names without the version).
   `SHA256SUMS.txt` includes both checksums. Run setup, not the bare app EXE.
   Each setup refuses the other architecture. In-place updates follow the
   architecture recorded in `studio-install.json`, so an x64 install on an ARM
   PC keeps receiving x64 updates; to switch, uninstall (data is kept) and run
   the ARM64 setup. The updater downloads the setup named with the release's
   exact version and only accepts the unversioned name in older releases;
   it never substitutes the other architecture.
2. x64: Windows 10/11 **x64** and .NET Framework **4.6.2+**. ARM64: Windows 11
   on ARM and .NET Framework **4.8.1** (built into Windows 11). Both need Microsoft's
   **WebView2 Evergreen Runtime**. Setup checks them and offers Microsoft's
   download page when WebView2 is absent; install it and retry. It does not
   silently switch to an old browser engine.
3. Setup installs to `%LOCALAPPDATA%\Programs\LearnOnTheRoad Studio` by
   default, creates a Start menu shortcut and an uninstall entry. Start Studio
   from the shortcut. The EXE, window and
   taskbar show the open-book/blue-audio-wave icon on a grey disc, transparent
   outside the disc, with LearnOnTheRoad branding (icon:
   `desktop/assets/learnontheroad.ico` from `docs/design/learnontheroad.ico`). Python and
   Node are not required for the installed app: **Python 3.12 for the setup's
   architecture is bundled**, including native dependencies and the WebView2
   managed assemblies/loader. The ARM64 app is native ARM64 (Python, ONNX
   Runtime, sherpa-onnx, lameenc, WebView2 loader). Because `clr-loader` has no
   ARM64 host, it starts .NET Framework via a built-in COM host and an AnyCPU
   bridge DLL. Only the 32-bit Inno Setup installer stub runs emulated.
   WebView2 Evergreen is an external browser runtime, not a Python package.
   Builds are unsigned until the
   optional [CI code-signing configuration](release.md#windows-exe-signing-cli-and-desktop)
   is set up; PR builds always remain unsigned. A valid signature identifies
   the publisher but does not guarantee SmartScreen reputation. Do not bypass
   security warnings automatically.

The portable ZIP remains an internal CI artifact, not the normal download.
ZIPs downloaded with a browser carry Windows' Mark-of-the-Web. Current builds
ship `LearnOnTheRoad-Studio.exe.config` (`loadFromRemoteSources`) and remove the mark
from bundled DLLs at startup, and the build tests a marked copy. With older
builds (up to v0.1.0-beta.2), the window could fail loading Python.Runtime.
The v0.1.3 ZIP contained the managed WebView2 DLLs but could fail resolving
`Microsoft.Web.WebView2.Core.dll`. Current startup resolves the known
`_internal\webview\lib` bundle layout explicitly. Reinstall using the new setup;
do not copy DLLs from another machine or add a system-Python dependency.

Starting Studio shows a splash screen (logo, status in the app language) about
one second after launch, before Python has loaded. The main window stays hidden
until its interface has loaded, then replaces the splash. If loading does not
report back within 60 seconds, the unready window is never shown: the splash
closes and a startup error asks to start Studio again. A startup error
closes the splash before the error message appears. Command-line modes and the
background worker processes show no splash. Startup also defers loading the
GitHub Copilot SDK and the phone pairing server until they are needed.

The app needs no Windows service, no administrator rights and no cloud server.
Uninstall through Windows **Installed apps** after production finishes.
User data is intentionally kept; setup/uninstall never force-stop a generation.

## Updates and recovery

**Settings → Update Studio** shows the installed and available version.
Checking uses this public repository's latest **stable** GitHub release,
ignoring equal/older versions; no credentials or background update timer are needed.
Choose **Download and verify setup**, then explicitly confirm **Install and restart**.
Download, checksum validation, preparation and failure are separate UI states.
Installation is disabled while any generation is running/cancelling, and the
backend rechecks that condition under the job lock.

The updater accepts only the canonical setup and `SHA256SUMS.txt` release URLs
from this repository. It verifies SHA-256 **before running setup**. If the
installed Studio EXE has a valid Authenticode signature (CI signing configured),
the downloaded setup must also be validly signed by the same publisher subject;
otherwise it is rejected without changes. Unsigned installations rely on the checksum.
Setup's staging mode extracts only the built program inventory into a fresh
directory; there is no generic untrusted ZIP extractor. Unsafe paths, path
aliases, symlinks/junctions and unrelated-file collisions are rejected.
The inventory never includes courses, settings, credentials, signing keys or
job/resume state. `_internal` is reserved for app runtime files; keep personal
files outside it. For legacy ZIP installations without an inventory,
unrecognized files are retained rather than deleted.

A copied helper outside the program directory waits for the old process and
desktop lock, backs up files, updates the same directory through setup and
runs pipeline/import/**real GUI** checks before restarting. Failed setup or
startup restores the previous program files and uninstall log. Setup may have
already refreshed the Windows uninstall display version/shortcut; a binary
rollback does not undo that cosmetic registration change.

Staged downloads, a helper, setup log, journal and backups remain under
`%LOCALAPPDATA%\CarLearnStudio\studio-update-*` (or `CARLEARN_DESKTOP_HOME`).
They require disk space for the download plus two runtime copies and a backup.
`update-result.json` surfaces the outcome after restart.
If Windows/power loss interrupts recovery, do not start the partial app:
rerun the **copied helper EXE** with `--apply-update` and that directory's
`plan.json`. It restores the journaled backup first; then download/retry.
When a custom data directory is inside the program folder, staging uses the
Windows temporary directory instead, keeping the helper outside locked files.
For persistent file locks or a corrupt helper, close Studio and repair with
the previous setup. Keep backups until recovery is complete.
Updates require network access and a writable installation; they do not
elevate or bypass antivirus/Windows security decisions.

## Running from the repository

Prerequisites: [uv](https://docs.astral.sh/uv/) with Python 3.12,
Node.js 22+, .NET Framework 4.6.2+ and WebView2.
From the repository root:

```powershell
Set-Location desktop
npm ci
npm run build
uv sync --locked
uv run learnontheroad-desktop
```

Build setup locally (requires Inno Setup 6):

```powershell
Set-Location desktop
.\build.ps1
```

The public result is `desktop\dist\LearnOnTheRoad-Studio-Setup-<version>-windows-<arch>.exe`
(`<version>` is `RELEASE_VERSION`, else the desktop package version);
an internal portable ZIP is also produced. `<arch>` is the architecture of the
uv Python (`x64` or `arm64`); set `STUDIO_ARCH` to fail fast on a mismatch.
There is no cross-compilation: build ARM64 on Windows on ARM with a native
ARM64 Python (CI uses the `windows-11-arm` runner). The build checks the
launcher's PE machine type and the smoke test's runtime architecture.
The build bundles Python, Studio, the native TTS/MP3 libraries and the UI.
Both Atkinson fonts for course visuals are included and made available to the
worker via `CARLEARN_STUDIO_FONT_DIR`; the smoke test actually loads them.
The Copilot runtime and verified Piper voices are downloaded on demand, as in
Studio. Plan for an internet connection and enough free disk space on the first
run; Piper voices and the on-demand Copilot CLI are not bundled.

## Sign-in

Under **Settings**:

- **"Sign in to Copilot"** opens the installed Copilot CLI in a separate
  console window. Complete the sign-in there interactively, then choose
  **"Check sign-in"**. The CLI must be on the PATH for this.
- Alternatively, enter a GitHub token with Copilot permission and choose
  **"Save securely"**. An arbitrary repository token is not sufficient.
  The token is stored only in the **Windows Credential Manager**, service
  `CarLearn Studio`, account `copilot`. It is never returned to the UI.
- **"Remove token"** deletes only this vault entry, not the CLI sign-in.

The first check can take longer because of the runtime download (timeout:
120 seconds). Without sign-in, generation fails visibly.
Never put tokens in command lines, screenshots, logs or Git files.
The desktop app sets a vault token only in the isolated worker environment.

## Language

The app UI is available in German and English. By default it follows the
Windows display language (German for any language other than English).
Under **Settings → "Language"** you can choose **"Windows language"**,
**"Deutsch"** or **"English"**. The choice is stored in `settings.json` in the
data folder (see [Data and logs](#data-and-logs)) and applies immediately,
including error messages, the close prompt and Studio progress messages of new
productions. Status texts already saved with older jobs keep their language.

The course language (**"Audio course language"** in the **"Create course"**
form, German or English) is independent of the UI language.

## Creating and resuming a course

Choose **"Parallel chapters"** in the creation form: **2–5**, default **2**.
AI chapter writing overlaps with local audio/visual generation: media can start
as soon as a draft is ready, without waiting for all chapter drafts. Speech
segments run in a CPU process pool capped at
`min(chapter_parallelism, max(1, cpu_count // 2))` speech workers. Each process
uses `max(1, min(4, cpu_count // (2 * speech_workers)))` native inference threads.
Tasks are the original draft paragraphs, not arbitrary sentence splits, to
preserve prosody and avoid audible seams. Paragraph results are assembled in
original order with sample-accurate boundaries before encoding, preserving cue
alignment and existing cache keys.
More parallel chapters need more RAM and CPU; the speedup depends on the PC and
Copilot throughput.
A matched four-chapter real-Piper benchmark took 101.17 s with the previous
threaded implementation and 81.95 s with the process pool (19% less time,
1.23x speedup in that pair only). The repeat pair took 198.24 s threaded
versus 179.88 s with the process pool (9.3% less time, 1.10x speedup).
Measured improvement was therefore about 9-19% across these serial runs;
encoding also varied from about 0.65 s to 1.1-1.7 s and visuals from about
0.4 s to 0.7-1.0 s. The cause of this variability has not been verified.
These are not controlled full-course measurements or a guarantee for a
72-chapter course. Process startup and the native thread budget can also
outweigh gains on small jobs.
The voice model is verified and extracted once per build; workers load it from
that directory. A stamp of per-file SHA-256 hashes then lets later builds and
resumes re-hash the extracted files (about 1.1–1.5 s measured with Thorsten-high)
instead of decompressing the 115 MB archive again (37–39 s measured); any
mismatch falls back to the full verify-and-repair extraction.
The choice is saved with the job and reused by **"Resume production"**, including
after restarting Studio (older jobs use 2). The finished course always retains
the original chapter order. Progress counts completed chapters, which may finish
out of order. Failure or cancellation stops remaining work without publishing a
partial package; finished drafts/audio remain cached. Cache keys and formats are
unchanged; no migration or cache clearing is required. The Windows executable
dispatches multiprocessing children before desktop argument parsing or UI startup.

1. Under **"Create course"**, enter an HTTPS URL from `learn.microsoft.com`:
   a certification, learning path, module or single unit.
2. Choose **Deutsch** or **English** as the **"Audio course language"** and a
   **"Voice"** ("Stimme"): male or female (German: Thorsten/Kerstin, English:
   Lessac/Norman). Changing the language selects that language's original
   default voice; **"Resume production"** keeps the saved voice. The library
   shows the voice of each course. When
   you leave the URL field, the app detects the **"Exam code"** (e.g. `GH-200`,
   `AB-730`) and **"Course title"** of the page (only the course page is read,
   no AI). Both are prefilled and editable; **"Detect"** reads them again.
   Leaving a field empty means "automatic"; clearing a previously detected code
   removes it. Codes must match `^[A-Z]{2,5}-\d{2,4}$`; titles may have up to
   200 characters without control characters. Courses are shown everywhere as
   "GH-200 · Title".
3. Optionally enter **"Authoring notes"** (multi-line, at most 2000 characters,
   counter below the field), e.g. "More practical examples", "Repeat
   exam-relevant terms" or "Keep technical terms in English". Copilot takes
   them into account for structure and text (Studio `instructions`). Markup,
   code and `<<<`/`>>>` are not allowed. The notes are shown on the production
   card, in the library (expandable) and stored in the package
   (`authoringNotes`); **"Resume production"** uses the saved notes. Changed
   notes produce new chapter texts; identical notes hit the draft cache. Then
   start **"Create audio course"**.
4. The **02 / Production** card shows the state as a badge: **Running**,
   **Interrupted**, **Failed** or **Done**. The phases are **Preparing**,
   **Reading sources**, **Writing chapters**, **Audio & visuals** and
   **Package ready**. While the worker is active, the dot of the current phase
   pulses, a shimmer runs across the progress bar and an elapsed-time counter
   (m:ss) keeps counting. Once the sources have been read, the course title
   appears above the phase. Below it, the title of the chapter currently being
   worked on is shown with a counter, e.g. "Chapter 1 of 8" while the first
   chapter is being produced (long titles are shortened; the full title is in
   the tooltip), followed by the latest status message. Out-of-order progress
   identifies the actual chapter, not the next chapter after the finished count.
   Media queue updates (`phase=chapter`, `chapter=0`, empty title) instead show
   the completed media count; they do not identify a current chapter.
   The current detail distinguishes source reading, drafting, speech synthesis,
   encoding, visuals and packaging, with segment/visual counters when available.
   It shows elapsed phase/chapter time and an estimated remaining time for
   **that phase only**, never a whole-course ETA. Unknown estimates are omitted.
   Draft events can interleave after media starts. Drafting and media can both
   be active in the stepper; drafting is only marked
   complete when its own chapter counter is complete. Older jobs/events keep
   their existing chapter-counter and stepper fallback. Phase timing messages
   also appear in the existing log as localized `phase.draft`,
   `phase.synthesis`, `phase.encode`, `phase.visuals` and `phase.packaging`
   messages with phase/chapter elapsed time; there is no separate `timing.phase`
   event. The latest progress details survive restart, while
   resuming clears stale estimates until fresh events arrive. If no new message
   arrives for more than 60 s, a **"Still working …"** hint appears; long
   chapters take that long to synthesize. If the Windows setting to reduce
   animations is enabled (`prefers-reduced-motion`), the animations are
   omitted and the texts remain. Progress is saved persistently.
5. **"Stop"** requests a cooperative cancellation. A running crawl, model or
   synthesis step may still take some time. When closing, the app waits briefly
   and terminates the worker if necessary, including its recursive SDK and
   speech-process descendants, escalating to a kill if they do not exit.
   Cleanup is scoped to the owned worker PID/tree, not process names; unrelated
   Python processes and other course jobs are not targeted. This cleanup
   requires the desktop shutdown path and a live worker parent; an external
   hard kill or an already-orphaned pool needs separate parent-death handling.
6. After a stop, error, crash, closed app or PC restart, the production card
   shows **Interrupted** or **Failed** on the next start, with the button
   **"Resume production" ↻**. This restarts the same job and reuses everything
   already finished:
   - chapter texts from `drafts\` (no new Copilot call),
   - synthesized chapters from `audio\` (no new speech synthesis).
   Visuals are re-rendered in seconds and sources are read again. A cancellation
   during source reading (1 %) therefore simply resumes there.
   **"Discard / start over"** removes the job and puts the URL and language back
   into the form. The content-addressed caches are kept, so unchanged chapters
   are reused even after starting over.
   You can also do this under **"Library" → "Drafts & interrupted jobs"**.

**Background:** Production runs in its own worker process, independent of the
current view. Switching to Library, Pair phone or Settings does not interrupt
it. While it is running, the sidebar shows the running production with its
progress (n %) and course title; clicking it returns to the production card.
It ends only via **"Stop"** or by closing the app. If you close the app during
a production, it asks for confirmation whether to cancel the production and
close (default: No). After closing, **"Resume production"** picks up again.

At most one desktop job runs at a time. For a short trial run, use a single
Learn unit instead of an entire certification page.
Errors and interruptions are shown explicitly; unfinished packages are neither
shown as finished nor shared via the library.

## Library and transfer

**"Library"** shows finished courses as "Exam code · Title" with language,
duration and chapter count. **"Open in Explorer"** opens the package folder;
every `course.clpkg` can also be transferred via the Android file import.
Below the title is the original URL that was entered (`originalUrl` in the
package); **"Open original" ↗** opens it in the default browser, e.g. to revisit
the Learn page. Authoring notes can be expanded there.

**"Rename"** changes the title and exam code of a finished course without a new
production: the manifest and cover are rewritten and the package is re-signed
with the local Ed25519 key (Studio `retitle_package`). The page's original
title (`officialTitle`) is kept and shown as a tooltip and in the form. If the
course is already on the phone, the card indicates that it was renamed and
should be sent again; the phone then replaces the course and keeps the
listening progress. The rename form keeps the **original address** visible and
lets you correct it (only `https://` with a host name, at most 2048 characters,
no spaces, quotes, `<>`, backslash or backtick – the same rule as Studio and
the Android import). The correction is written to the package as `originalUrl`,
like the title and code, and the package is re-signed; after sending it again,
the phone also sees the new address.

### Preview player ("Listen")

**"Listen" ▶** on a finished card opens the course for a test listen before it
goes to the phone:

- Chapter list on the left, switch by clicking; playback continues
  automatically at the end of a chapter.
- Play/pause, ±15 s, position slider and **"Speed"** 0.75×–2×.
- Visuals run in sync with `cues.json` using the same rule as on the phone
  (half-open ranges; on overlap, the cue that starts later wins). The cover is
  shown before the first cue.
- **"Show text"** shows the transcript (segments) with the current position
  highlighted; clicking a paragraph jumps there. The key takeaways are listed
  below.

Security: Before playback, the app verifies the manifest's Ed25519 signature
against its own Studio key, then every file read against its SHA-256 from the
manifest. Media paths are restricted to `mp3/png/webp/jpg`; texts containing
markup are rejected. Nothing is extracted and nothing is served over the
network: audio and images are passed directly to the interface as `data:` URLs
(CSP `media-src data:`). Foreign or modified packages show an error message
instead of playing.

Possible follow-up (not yet implemented): mark problematic passages with a
timestamp and regenerate a single chapter.

### Deleting

**"Delete"** is available on every course in the library, on cancelled or
failed jobs under drafts, and on the production card. A confirmation dialog
names the exam code and title, e.g. "GH-200 · GitHub Actions".

- The package `course.clpkg` and the job folder `desktop-jobs\<id>` with status
  and working data are removed.
- A running production is only stopped and then deleted after explicit
  confirmation (**"Stop and delete"**).
- A pending entry in the phone outbox is withdrawn.
- **Nothing** is deleted on the phone. Courses already imported stay there
  until you remove them in the app.
- The shared chapter and audio cache (`drafts\`, `audio\`) is kept so that
  generating the same URL again is fast.

### Sending to the phone

1. Put the PC and the phone on the same **private Wi-Fi**.
2. In the library (or on the finished production card), click
   **"Send to phone"**. The app starts HTTPS sharing itself if needed and puts
   the course into the **outbox**.
3. **Phone already paired:** Open LearnOnTheRoad on the phone. It queries the outbox,
   downloads the course and confirms the import. The card shows in turn that
   it is waiting for the phone, the transfer progress (n %), that the phone is
   importing, and finally **"On the phone ✓"**.
4. **Not yet paired:** The QR code appears directly at the top of the view. In
   the LearnOnTheRoad app, tap **"Scan QR code"**; it then continues automatically
   with step 3.

If the transfer needs to be repeated (e.g. after renaming), use
**"Send again"**.

Pairing **persists across app restarts**: the TLS certificate (fingerprint),
signing key and access token are stored persistently in the data folder, the
paired phone in `phone.json`. Scanning again is not necessary.
**"Pair phone" → "Unpair"** revokes access (the token is deleted); a new scan
is required afterwards. After a restart, sharing is off until
**"Send to phone"** or **"Start sharing & QR code"** is clicked again; queued
courses stay in the outbox.

### Pair phone (tab)

1. Open **"Pair phone"**. The app detects this PC's private IPv4 address
   automatically: active Wi-Fi and Ethernet adapters with a default gateway
   come first. Virtual adapters (Hyper-V/vEthernet, WSL, VPN, Docker,
   Bluetooth) are never preselected. The network of the last paired phone is
   preferred.
2. **"Start sharing & QR code"** binds HTTPS to this address only, port
   **8765**, and immediately shows the QR code with address, port, certificate
   fingerprint and one-time token. If Windows Firewall asks, allow only the
   private network.
3. In the Android app, tap **"Scan QR code"**. Older app versions without a
   scanner: open the QR code with a scanner app; the `carlearn://` link opens
   LearnOnTheRoad.
4. **"Stop sharing"** shuts down the server. A pairing code is valid exactly
   once.

**"Advanced":** If there are several suitable addresses (e.g. Wi-Fi and LAN),
choose a different one; manual entry is only offered if none is detected.
**"Search network again"** rereads the adapters. Every address goes through
the same check: private IPv4 only, no loopback, link-local, multicast or
`0.0.0.0`. Gateway detection uses only the local routing table (UDP `connect`
without sending a packet).

**QR codes are secrets. Do not publish them.** No binding to `0.0.0.0`, public
IPs or host names, no port forwarding. On Windows the server binds exclusively
(`SO_EXCLUSIVEADDRUSE`): a second process cannot share port 8765, so requests
never end up at a stale instance.

### HTTPS interface

Unchanged from Studio: `GET /pair`, `GET /jobs/<id>`, `GET /jobs/<id>/package`.
All other endpoints require the paired bearer token (otherwise 401):

| Endpoint | Response |
|---|---|
| `GET /library` | all finished packages `{"packages":[…]}` |
| `GET /outbox` | only packages marked for sending (state waiting/transferring/sent) |
| `POST /outbox/<id>/received` (body `{}`) | 204 after a successful import on the phone; 404 if not in the outbox |

Entries: `id` (32 hex, matches `^[A-Za-z0-9_-]{1,64}$`), `title`, `examCode`,
`language`, `chapterCount`, `durationMs`, `sha256`, `sizeBytes`. Other `POST`
requests return 405 (sharing is otherwise read-only). Packages are signed with
the key whose `publicKey` is returned by `/pair`. The same `id` with a new
`sha256` (rename) replaces the course on the phone. A phone without outbox
support treats a 404 on `/outbox` as "Studio without outbox". The QR URI
remains `carlearn://pair?host=&port=&fp=&token=`.

## Data and logs

Default: `%LOCALAPPDATA%\CarLearnStudio`.

The legacy directory and credential-vault service `CarLearn Studio` are
intentional compatibility identities; the rename does not move your library,
keys or credentials ([ADR 006](adr/006-learnontheroad-rename.md)).

| Content | Purpose |
|---|---|
| `desktop-jobs\<id>\request.json` | URL, language, voice, optional title/exam code and authoring notes; no credentials |
| `desktop-jobs\<id>\status.json` | Persistent job state |
| `desktop-jobs\<id>\course.clpkg` | Finished package |
| `drafts\` | Validated chapter drafts for resuming |
| `audio\` | Fully synthesized chapters (MP3 + timestamps, SHA-256-verified) for resuming |
| `voices\` | Local, verified TTS models |
| `signing.key`, `tls.key`, `access.token` | Private Studio identity; restrictive Windows ACLs set by Studio |
| `phone.json` | Paired phone: address, pairing and last-seen time |
| `settings.json` | App settings, e.g. the UI language |
| `desktop.log` | Last 200 sanitized phase/error messages |

`CARLEARN_DESKTOP_HOME` can be set for an isolated data folder.
The app does not overwrite the default data folder of a separately running
Studio CLI. Back up the signing key: if it is lost, the phone must be paired
again. The Copilot token is **not** stored in this data folder but in the
Windows vault.

The UI is bundled locally, has no CDN dependency, does not load course HTML
pages and renders text with React escaping. There is no separate UI REST API.
pywebview may serve the local static UI files internally via loopback; this
server contains no desktop API. The bridge exists only in the local WebView.
The CSP blocks network access from the UI; `unsafe-eval` is required for
pywebview's bridge evaluation, not for model content.

## Troubleshooting

| Symptom | Action |
|---|---|
| WebView2 Evergreen missing | Install Microsoft's Evergreen Runtime as directed by setup; Python is not needed |
| `Cannot find Microsoft.Web.WebView2.Core.dll` / missing bundled DLL | Run the current complete setup to repair program files; the managed assembly is shipped, not supplied by Evergreen or Python |
| Python.Runtime startup error in an old ZIP | Use the current setup; the build verifies the marked bundle and actual GUI initialization |
| "UI missing" when running from source | Run `npm ci` and `npm run build` in `desktop` |
| Not signed in | Check the CLI sign-in or the Copilot-enabled vault token |
| "Copilot CLI missing" when signing in | Install the CLI and check PATH; alternatively use a vault token |
| First run is slow | Voices/runtime are downloaded once; check disk space and internet |
| ONNX DLL error | Repair the installed bundle; for source development use Python 3.12 x64 and locked dependencies |
| `FileNotFoundError … lexicon.de.yaml` | Run current setup or rebuild with `build.ps1`; then resume the job in the library |
| Update unavailable/checksum mismatch | Retry later; stable releases must contain the canonical setup and matching SHA256SUMS.txt. No program files are replaced |
| Update rollback failed | Keep the update directory/backups; close Studio and run the copied helper again or repair with the previous setup |
| Cancelling takes time | The running step ends cooperatively; then use **"Resume production"** |
| "Still working ..." stays for a long time | Long synthesis/encoding steps can take time; check the current phase, segment counter and timing log. Estimates cover only the current phase. If it hangs, close the app and use **"Resume production"** - finished work is kept |
| Phone cannot reach the PC | Under **"Advanced"**, choose the address of the shared Wi-Fi; private network, firewall port 8765, no guest network/AP isolation |
| No address detected | Connect the PC to the home network, use **"Search network again"** or enter it manually under **"Advanced"** |
| QR already used | Stop sharing and start it again |
| **"Send to phone"** stays at waiting for the phone | Open LearnOnTheRoad on the phone (same Wi-Fi); allow port 8765 in the firewall for the private network |
| Phone asks to pair again | Pairing was revoked or the data folder changed: scan the QR code again |
| Port 8765 in use | Another LearnOnTheRoad instance/`learnontheroad-studio serve` is running; stop it |
| Exam code is rejected | Use a format like `GH-200`, or clear the field |
| Notes are rejected | At most 2000 characters, text only: no HTML/markup, no code blocks, no `<<<`/`>>>` |
| **"Open original"** is missing | Older jobs without a stored URL; enter an `https://` address under **"Rename"** |
| **"Listen"** reports an invalid signature | The package was modified or created with a different data folder/key; regenerate the course |
| **"Delete"** reports "file in use" | Close the preview player or wait for a running transfer, then delete again |
| Older Android app shows no PC library | Use the file import until the library client is installed |

## Development and quality

```powershell
Set-Location desktop
uv run ruff check .
uv run ruff format --check src tests
uv run mypy
uv run pytest
npm run lint
npm test
npm run build
uv run python -m learnontheroad_desktop --selfcheck
uv run python -m learnontheroad_desktop --smoke
```

Tests replace Copilot and the pipeline with fakes; one HTTPS test uses loopback
only and checks pairing, authentication and package download. No real model
access in CI. `desktop-ci.yml` checks Windows and uploads setup plus internal artifacts.
`--selfcheck` corresponds to `learnontheroad-studio selfcheck` (version and number of
lexicon entries as JSON, exit code ≠ 0 if the lexicon is missing). `--smoke`
additionally checks the native bundled imports, fonts and the German
pronunciation lexicon without sign-in or a course run; `build.ps1` runs both
against the finished EXE. `--gui-smoke` initializes a real hidden EdgeChromium
window; it has no controller, production, credentials or network API.
`build.ps1` checks a fresh marked ZIP and invokes `test-install.ps1` for a
fresh temporary setup, missing-DLL diagnosis, upgrade and uninstall/data
preservation without production shortcuts/registration or developer tools in PATH.
New data files in `studio/` must be added to
`build.ps1` via `--add-data`. Progress texts come from Studio (`message`) in
the UI language selected when the production starts; `stage` and the other
status fields stay unchanged.
Repairing with a previous setup does not change user data.

### Security boundaries (OWASP check of the desktop integration)

This is not an independent penetration test. The review covered the new
desktop code, its trust boundaries and the automated regression tests;
unchanged Studio and Android components keep their own security reviews.

| Category | Desktop control / remaining limit |
|---|---|
| A01 Access control | HTTPS package list and downloads require the paired token; no arbitrary file paths in the bridge |
| A02 Cryptography | Windows vault for Copilot; Studio Ed25519, TLS and fingerprint pinning reused |
| A03 Injection | React escaping, CSP, no shell interpolation; a regression test checks HTML in error messages |
| A04 Design | Network sharing is opt-in and read-only; at most one worker; no unfinished packages in the list |
| A05 Configuration | Specific private IPv4, no wildcard bind; UI local only, no debug WebView |
| A06 Components | Locked Python/npm dependencies; npm production audit without findings; no full Python CVE audit |
| A07 Authentication | One-time pairing code; stored Copilot token is never returned; sign-in can be checked explicitly |
| A08 Integrity | Signed packages and verified voices from Studio; optional Authenticode signing of the portable EXE, setup and uninstaller in trusted CI builds |
| A09 Logging | Sanitized, bounded phase/error messages; no SDK debug output or pairing URIs |
| A10 SSRF | Desktop validates via Studio's URL allowlist; the crawler re-checks redirects |

Before broad distribution, configure CI code signing and complete a dependency advisory scan.
The native UI, firewall dialog and phone transfer also need
a supervised Windows/device test; CI alone does not prove these integration
steps.
