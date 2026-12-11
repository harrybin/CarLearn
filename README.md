<p align="center">
  <img src="docs/design/feature-graphic-1024x500.png" alt="LearnOnTheRoad – Android app for certification learning on the phone, with optional Android Auto" width="720">
</p>

# LearnOnTheRoad

**Study for certifications on your phone – and keep listening in the car.** LearnOnTheRoad is an **Android app** that turns learning content (e.g. Microsoft Learn, certification AB-730) into audiobook chapters with **time-synced visuals**. Android Auto is an optional extra, not a requirement.

- 📱 **On the phone:** a full learning app – library, player with the diagrams fading in exactly when they are explained, full-screen visuals, subtitles, bookmarks and sleep timer. Learn on the couch, on the train or with headphones on a walk.
- 🚗 **In the car:** the same courses and the same progress in **Android Auto**. You listen, and a large-type "driving visual" appears as the cover.

Progress is shared: start a chapter on the phone and continue in the car (or the other way round). The app is available as an internal test on Google Play (`harrybin.carlearn`).

Repository: [harrybin/LearnOnTheRoad](https://github.com/harrybin/LearnOnTheRoad).
Formerly CarLearn; the Play applicationId, existing data and pairing protocols
stay compatible. See [ADR 006](docs/adr/006-learnontheroad-rename.md) for the
intentional legacy names and [store listing](docs/store-listing.md) for the
prepared, not-yet-published de/en metadata.

## Screenshots

### Android phone

<p align="center">
  <img src="docs/images/phone-library.png" alt="Library on the phone with the AB-730 course and the Continue listening card" width="240">
  &nbsp;
  <img src="docs/images/phone-player.png" alt="Player on the phone with a synced visual, subtitles and timeline markers" width="240">
  &nbsp;
  <img src="docs/images/phone-media-controls.png" alt="Media controls on the phone with the current driving visual as cover art" width="240">
</p>
<p align="center"><em>Phone: library with "Continue listening" · player with synced visual and subtitles · background playback with media controls (the cover is the same "driving visual" Android Auto shows)</em></p>

The optional [Hermes connection settings](docs/hermes.md#in-the-app) are shown
in the app guide; no credentials appear in the screenshots.

### Windows Studio

<p align="center">
  <img src="docs/images/studio-create.png" alt="LearnOnTheRoad Studio course form with source URL, language, Parallel chapters and authoring notes" width="360">
  <img src="docs/images/studio-progress.png" alt="LearnOnTheRoad Studio showing illustrative audio and visual production progress" width="360">
</p>

The built Studio interface with isolated documentation data: course creation
including **Parallel chapters**, and an illustrative production state.
See the [desktop guide](docs/desktop.md#screenshots) for larger images and the
finished-course library. No real production or sign-in was used for these captures.

| | |
|---|---|
| **Android app** | Phone + Android Auto. Kotlin, Jetpack Compose, Material 3, AndroidX Media3 (`MediaLibraryService`) |
| **LearnOnTheRoad Studio** | Python 3.12 (uv), runs locally on the PC: GitHub Copilot SDK, custom crawler, Pillow visuals, offline TTS (sherpa-onnx + Piper), MP3 with LAME |
| **PC app** | [LearnOnTheRoad Studio for Windows](docs/desktop.md): React + pywebview/WebView2, local pipeline, progress, drafts, vault sign-in, library and HTTPS pairing |
| **Hermes plugin** | Optional agent integration on your own Hermes/Docker host; orchestration instead of compute-heavy audio course production |
| **Interface** | Learning package `.clpkg`: ZIP with manifest, MP3s, PNGs, cues and signature ([format](docs/package-format.md)) |
| **Server services** | none, except the AI model via GitHub Copilot ([ADR 002](docs/adr/002-local-python-studio.md)) |

## Features

**On the phone**

- **Library:** courses with progress and collapsible chapter lists (collapsed by default). The **Continue listening** ("Weiterhören") card jumps to where you left off, even with chapters hidden. A file import accepts `.clpkg` packages; packages can also come directly from LearnOnTheRoad Studio (QR pairing) or the Hermes plugin.
- **Player:** speed 0.8–2×, ±15 s, sleep timer, bookmarks, "repeat passage". Visuals fade in in sync, the timeline shows a marker for each visual, and a tap opens the visual full screen. Subtitles show the current segment.
- **Bookmarks:** open **Bookmarks** ("Lesezeichen") from the library or player to list saved course/chapter positions and delete individual entries. Select an entry to play its exact audio position (also in a different course) or open its genuine passage/chapter source in an external browser. Older courses may offer only an explicitly labelled course-source fallback; without a safe source the browser action is disabled. New Studio/Hermes packages preserve source unit URLs on chapters and timed passages. Browser opening requires an installed browser and network access; audio stays offline.
- **Background playback:** media notification, lock screen and Bluetooth/headphone controls – like any audiobook app.

**In the car (Android Auto)**

- Browse tree *Continue listening → Courses → Chapters*. The cover changes per cue, voice search runs via `onPlayFromSearch`, plus custom actions ([details](docs/android-auto.md)).
- Visuals in the car are deliberately reduced to short, high-contrast "driving visuals"; the full diagrams are on the phone ([ADR 003](docs/adr/003-visuals-in-car.md)).

**Everywhere**

- **Offline-first:** after import the app needs no network.
- **Secure:** packages are treated as untrusted. The import checks for zip slip and zip bombs, requires SHA-256 for every file and strictly validates the schema. Markup in texts is rejected.

A sample course ships with the app: the **AB-730 excerpt** "KI im Arbeitsalltag" (AI in everyday work) with 4 chapters (about 2.5 minutes), 17 segments and 13 visuals, generated with [`tools/sample`](tools/sample/README.md).

## Quick start

Prerequisites: JDK 21, Android SDK with platform 37, and for Studio additionally [uv](https://docs.astral.sh/uv/).

```powershell
# Build, test and check the app
.\gradlew.bat assembleDebug testDebugUnitTest test ktlintCheck lintDebug koverVerify

# Install on a device/emulator
.\gradlew.bat :app:installDebug

# LearnOnTheRoad Studio (CLI)
cd studio; uv sync; uv run learnontheroad-studio --help; uv run pytest
```

For user-friendly course creation, run **LearnOnTheRoad-Studio-Setup-<version>-windows-x64.exe**
(Intel/AMD PCs) or **LearnOnTheRoad-Studio-Setup-<version>-windows-arm64.exe** (Windows 11 on ARM)
from a stable [release](https://github.com/harrybin/LearnOnTheRoad/releases).
The installed [Windows PC app](docs/desktop.md) includes Python and native
dependencies: **no separate Python or Node installation is required**.
x64 needs Windows 10/11 x64 and .NET Framework 4.6.2+; ARM64 needs Windows 11 on ARM
and .NET Framework 4.8.1 (built in). Both need WebView2 Evergreen;
setup ([Velopack](https://velopack.io/)) checks and installs missing prerequisites. Settings offers verified,
confirmed in-place updates without stopping active production. Uninstall keeps courses and settings.
Upgrading from v0.1.6 or older: close Studio and run the new setup once; Studio then removes the old copy.
Android plays offline; Hermes automates agent tasks on your own host. Long TTS jobs
belong on a suitably powerful PC rather than a low-power host.

```powershell
# From the repository root: Windows PC app
Set-Location desktop
npm ci
npm run build
uv sync --locked
uv run learnontheroad-desktop
```

Older portable ZIPs could fail loading Python.Runtime or resolving the managed
WebView2 DLL. Use the current complete setup rather than copying DLLs or
installing Python. Details: [Windows installation](docs/desktop.md).

For testing in Android Auto, see the [DHU guide](docs/android-auto.md#testing-with-the-desktop-head-unit-dhu).

## Project structure

```
app/                 Android app (phone UI + Android Auto declaration): navigation, theme, manifest
core/model           Package format v1: data model and strict ManifestParser
core/data            Secure .clpkg import, course repository, listening progress
core/playback        Media3 service, browse tree, cue engine, artwork provider
core/studio          Pairing with LearnOnTheRoad Studio (QR payload, pinning)
core/designsystem    Colors, typography (Atkinson Hyperlegible), components
feature/library      Library
feature/player       Player with visual sync
studio/              LearnOnTheRoad Studio (Python, uv)
desktop/             Windows PC app (React, pywebview; uses studio/ as a library)
tools/sample/        Generator for the sample package
docs/                Plan, architecture, ADRs, design assets
```

## Documentation

**User manual:** [Benutzerhandbuch (Deutsch)](docs/benutzerhandbuch.md) – installation,
course creation, playback, pairing and troubleshooting.

**Combined release:** [release-all](docs/release.md#all-products--google-play-testing--gated-production)
builds all Android, Studio, desktop and Hermes artifacts into one GitHub
release, uploads the Android AAB to a Play testing track and then promotes it to
Play production after approval in the `play-production` environment. The default
`build_only=true` creates no tags or publications. Hermes users can install the
plugin straight from a release ([Hermes](docs/hermes.md#install-from-a-github-release)).

[Project plan](docs/plan.md) · [Architecture](docs/architecture.md) · [Content pipeline](docs/content-pipeline.md) · [Package format](docs/package-format.md) · [Android Auto](docs/android-auto.md) · [Studio](docs/studio.md) · [Release](docs/release.md) · [Store listing](docs/store-listing.md) · [Privacy](docs/privacy.md) · [Design](docs/design/README.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · ADRs [001](docs/adr/001-tech-stack.md) [002](docs/adr/002-local-python-studio.md) [003](docs/adr/003-visuals-in-car.md) [004](docs/adr/004-offline-tts-mp3.md)

[Windows PC app: installation and usage](docs/desktop.md) ·
[ADR 005: desktop architecture](docs/adr/005-windows-desktop.md)

## Community and releases

See [Contributing](CONTRIBUTING.md) for setup, tests and pull requests,
[Support](SUPPORT.md) for questions and bug reports, and the
[Code of Conduct](CODE_OF_CONDUCT.md) for community expectations. Please read
the [Security Policy](SECURITY.md) before reporting a vulnerability.

GitHub Actions runs [CI workflows](.github/workflows/) for the affected
components; their path filters mean not every workflow runs on every pull
request. CodeQL also runs on pull requests. Release history and release notes
are maintained in [GitHub Releases](https://github.com/harrybin/LearnOnTheRoad/releases),
with the publication process documented in [Release](docs/release.md).
Citation metadata is available in [CITATION.cff](CITATION.cff).

## License notes

The project is licensed under the [MIT License](LICENSE).

The learning content from Microsoft Learn is licensed under CC BY 4.0. LearnOnTheRoad packages state source and license and are intended for private use only. The sample course is an original summary in our own words. The Piper voices *Thorsten* (`de_DE-thorsten-high`) and *Kerstin* (`de_DE-kerstin-low`) are licensed under CC0, *Norman* (`en_US-norman-medium`) is based on public-domain LibriVox recordings, and *Lessac* (`en_US-lessac-high`) is subject to the Blizzard 2013 Lessac license. The Atkinson Hyperlegible font is licensed under the SIL Open Font License.

## Kurzfassung (Deutsch)

LearnOnTheRoad ist eine **Android-App**, die Lerninhalte in Hörbuch-Kapitel mit synchronen Visuals verwandelt.
Gelernt wird **auf dem Handy** – mit Bibliothek, Player, eingeblendeten Diagrammen und Untertiteln – und
genauso **im Auto über Android Auto**; der Fortschritt ist derselbe.
Kurse entstehen lokal mit LearnOnTheRoad Studio (PC-App oder CLI) und kommen als `.clpkg` aufs Handy.
Die App spielt offline ab; einziger Online-Dienst ist das KI-Modell über GitHub Copilot.
Das [deutsche Benutzerhandbuch](docs/benutzerhandbuch.md) erklärt Einrichtung,
Kurserstellung, Wiedergabe und Fehlerbehebung.
