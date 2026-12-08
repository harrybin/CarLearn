# Copilot instructions – LearnOnTheRoad

LearnOnTheRoad is a **phone-first Android learning app** that plays certification-learning audiobooks with time-synced visuals. Android Auto media playback is optional. Content is produced locally by **LearnOnTheRoad Studio** (Python) and delivered as a `.clpkg` package. Read `docs/plan.md`, `docs/architecture.md` and `docs/adr/` before larger changes.

## Hard constraints

- **No server services** except the AI model via the GitHub Copilot SDK (ADR 002). No Azure, no BYOK keys, no backend. TTS and MP3 are produced by our own code (sherpa-onnx + Piper, lameenc).
- App: Kotlin, Jetpack Compose, Material 3, AndroidX Media3. No React Native, MAUI, Flutter (ADR 001).
- Android Auto shows **no custom screens**. Visuals reach the car only as media-session artwork (`drivingImage`, ≤ ~6 words, high contrast) (ADR 003).
- Package content is **untrusted**: keep `ManifestParser`/`PackageImporter` validation strict (no markup, https only, path whitelist, SHA-256, size limits). Never render HTML/JS/SVG from packages.
- compileSdk 37.1 (required by Compose BOM 2026.12), targetSdk 36, minSdk 26, JDK 21.
- Repository: `harrybin/LearnOnTheRoad`. Kotlin namespace: `de.harrybin.learnontheroad`; app classes use `LearnOnTheRoad*`. Play applicationId `harrybin.carlearn` and debug suffix stay unchanged. Preserve persisted data, queued workers, signing keys, `carlearn://` pairing, MIME types and media action identifiers; see [ADR 006](../docs/adr/006-learnontheroad-rename.md). Existing ADRs are historical and must not be rewritten.

## Build & test

```powershell
$env:JAVA_HOME='C:\Program Files\Android\openjdk\jdk-21.0.8'   # or any JDK 21
.\gradlew.bat ktlintCheck lintDebug testDebugUnitTest test koverVerify assembleDebug
cd studio; uv run ruff check . ; uv run mypy ; uv run pytest
```

## Code layout

- `core:model` – package format v1 + `ManifestParser` (pure JVM)
- `core:data` – `PackageImporter`, `CourseRepository`, `ListeningStore`
- `core:playback` – `CueEngine` (half-open ranges, last cue wins on overlap), `BrowseTree` (media IDs `root`, `continue`, `courses`, `course/<id>`, `chapter/<courseId>/<chapterId>`), `LearnOnTheRoadPlaybackService`, `ArtworkProvider`
- `core:studio` – pairing payload `carlearn://pair?host=&port=&fp=&token=`
- `feature:player`, `feature:library` – Compose UI; app strings in German
- `studio/` – Python package `learnontheroad_studio`, Python 3.12, uv, ruff, mypy strict, pytest with fakes (no network)
- `desktop/` – Python package `learnontheroad_desktop`, Windows UI for Studio
- `tools/sample/generate.py` – regenerates the bundled AB-730 sample package

## Style

- ktlint official style, 140 columns; Composables PascalCase. Keep logic out of Composables so it stays JVM-testable.
- Add focused unit tests for new logic; coverage gate ≥ 80 % for core modules.
- Update `docs/package-format.md` with any format change.
