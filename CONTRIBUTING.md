# Mitwirken an CarLearn

## Setup

- JDK 21 (z. B. das JBR aus Android Studio), Android SDK mit Platform 37, Build-Tools aktuell
- [uv](https://docs.astral.sh/uv/) für `studio/` und `tools/sample/`
- Android Studio (aktueller Kanal) für App-Entwicklung, Desktop Head Unit für Android-Auto-Tests

## Vor jedem Push

```powershell
.\gradlew.bat ktlintFormat
.\gradlew.bat ktlintCheck lintDebug testDebugUnitTest test koverVerify assembleDebug
cd studio; uv run ruff format . ; uv run ruff check . ; uv run mypy ; uv run pytest
```

## Konventionen

- **Kotlin:** ktlint `ktlint_official` (siehe `.editorconfig`, max. 140 Zeichen). `@Composable`-Funktionen sind PascalCase. Keine `!!` in Produktionscode, wo es vermeidbar ist.
- **Module:** Logik gehört in `core:*` und ist JVM-testbar (z. B. `CueEngine`, `BrowseTree`, `ManifestParser`). UI-Module enthalten nur Darstellung und ViewModels.
- **Tests:** JUnit 6 (Jupiter), MockK, Turbine. Kover erzwingt ≥ 80 % für `core:model`, `core:data` und `core:playback`. Die Cue-Engine bleibt bei 100 %. Bugfixes bringen einen Regressionstest mit.
- **Python:** ruff (inkl. Bandit-Regeln `S`), mypy `strict`, pytest ohne Netz (Fakes und Fixtures).
- **Paketformat:** Jede Änderung am Format braucht eine Aktualisierung von `docs/package-format.md`, Tests im `ManifestParserTest`. Inkompatible Änderungen erhöhen `formatVersion`.
- **Architekturentscheidungen** dokumentiert ein ADR unter `docs/adr/` (fortlaufend nummeriert).
- **Commits:** kurz, im Imperativ, Deutsch oder Englisch. Kein Commit von Secrets, Keystores oder `local.properties`.

## Branches und PRs

- Feature-Branches von `main`. PRs müssen `android-ci` bzw. `studio-ci` und CodeQL bestehen.
- UI-Änderungen bitte mit Screenshot (Handy) bzw. DHU-Screenshot (Auto).
- Änderungen an Android Auto: Die Checkliste in `docs/android-auto.md` muss erfüllt sein.
