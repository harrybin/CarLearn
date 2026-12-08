# Contributing to LearnOnTheRoad

## Setup

- JDK 21 (e.g. the JBR from Android Studio), Android SDK with platform 37, current build tools
- [uv](https://docs.astral.sh/uv/) for `studio/` and `tools/sample/`
- Android Studio (current channel) for app development, Desktop Head Unit for Android Auto tests

## Before every push

```powershell
.\gradlew.bat ktlintFormat
.\gradlew.bat ktlintCheck lintDebug testDebugUnitTest test koverVerify assembleDebug
cd studio; uv run ruff format . ; uv run ruff check . ; uv run mypy ; uv run pytest
```

## Conventions

- **Kotlin:** ktlint `ktlint_official` (see `.editorconfig`, max. 140 characters). `@Composable` functions are PascalCase. No `!!` in production code where avoidable.
- **Modules:** logic belongs in `core:*` and is JVM-testable (e.g. `CueEngine`, `BrowseTree`, `ManifestParser`). UI modules contain only presentation and ViewModels.
- **Tests:** JUnit 6 (Jupiter), MockK, Turbine. Kover enforces ≥ 80 % for `core:model`, `core:data` and `core:playback`. The cue engine stays at 100 %. Bug fixes come with a regression test.
- **Python:** ruff (incl. Bandit rules `S`), mypy `strict`, pytest without network (fakes and fixtures).
- **Package format:** every change to the format requires an update of `docs/package-format.md` and tests in `ManifestParserTest`. Incompatible changes increment `formatVersion`.
- **Architecture decisions** are documented by an ADR under `docs/adr/` (numbered sequentially).
- **Commits:** short, imperative mood, German or English. Never commit secrets, keystores or `local.properties`.

## Branches and PRs

- Feature branches off `main`. PRs must pass `android-ci` or `studio-ci` and CodeQL.
- Please include a screenshot (phone) or DHU screenshot (car) with UI changes.
- Changes to Android Auto: the checklist in `docs/android-auto.md` must be satisfied.
