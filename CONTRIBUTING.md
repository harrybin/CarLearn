# Contributing to LearnOnTheRoad

## Setup

- JDK 21, Android SDK with platform 37.1 and current build tools
- Python 3.12 and [uv](https://docs.astral.sh/uv/) for `studio/` and `tools/sample/`
- Node.js 22 and npm for the Windows desktop UI
- Android Studio (current channel) for app development, Desktop Head Unit for Android Auto tests

Run commands from the repository root unless noted otherwise. See
[Studio](docs/studio.md), [Desktop](docs/desktop.md), and
[Hermes](docs/hermes.md) for component-specific setup.

## Checks

Run the checks relevant to your change. For Android:

```powershell
.\gradlew.bat ktlintCheck lintDebug testDebugUnitTest test koverVerify assembleDebug
```

For Studio, from `studio`:

```powershell
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

For the Windows desktop app, from `desktop`:

```powershell
uv sync --locked
npm ci
uv run ruff check .
uv run ruff format --check src tests
uv run mypy
uv run pytest
npm run lint
npm run format:check
npm test
```

For the Hermes plugin, from `hermes-plugin`:

```powershell
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

The [CI workflows](.github/workflows/) define their full checks and path
filters. Some also build distributables or run platform-specific checks.
Run formatters such as `.\gradlew.bat ktlintFormat` or `uv run ruff format .`
when needed; review their changes before committing.

## Conventions

- **Kotlin:** ktlint `ktlint_official` (see `.editorconfig`, max. 140 characters). `@Composable` functions are PascalCase. No `!!` in production code where avoidable.
- **Modules:** logic belongs in `core:*` and is JVM-testable (e.g. `CueEngine`, `BrowseTree`, `ManifestParser`). UI modules contain only presentation and ViewModels.
- **Tests:** JUnit 6 (Jupiter), MockK, Turbine. Kover enforces ≥ 80 % for `core:model`, `core:data` and `core:playback`. The cue engine stays at 100 %. Bug fixes come with a regression test.
- **Python:** ruff (incl. Bandit rules `S`), mypy `strict`, pytest without network (fakes and fixtures).
- **Package format:** every change to the format requires an update of `docs/package-format.md` and tests in `ManifestParserTest`. Incompatible changes increment `formatVersion`.
- **Architecture decisions** are documented by an ADR under `docs/adr/` (numbered sequentially).
- **Commits:** short, imperative mood, German or English. Never commit secrets, keystores or `local.properties`.

## Branches and PRs

- Use a feature branch based on `main`; applicable CI checks must pass.
- Target `main`, explain the change and its motivation, and report checks run
  and any limitations in the pull request. CI workflows are path-filtered, so
  report skipped checks rather than assuming every workflow ran.
- Please include a screenshot (phone) or DHU screenshot (car) with UI changes.
- Changes to Android Auto: the checklist in `docs/android-auto.md` must be satisfied.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md). For questions and ordinary
  bugs use [Support](SUPPORT.md); do not disclose vulnerabilities in public
  issues (see [Security](SECURITY.md)).
