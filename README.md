<p align="center">
  <img src="docs/design/feature-graphic-1024x500.png" alt="CarLearn – Zertifikate lernen im Auto" width="720">
</p>

# CarLearn

**Lernen für Zertifikate im Auto.** CarLearn macht aus Lerninhalten (z. B. Microsoft Learn, Zertifikat AB-730) Hörbuch-Kapitel mit **zeitlich synchronisierten Visualisierungen**. Die App läuft auf dem Android-Handy und ist für **Android Auto** optimiert: Im Auto wird gehört, das passende „Driving Visual“ erscheint als Cover. Auf dem Handy erscheinen dazu die vollständigen Diagramme.

| | |
|---|---|
| **App** | Kotlin, Jetpack Compose, Material 3, AndroidX Media3 (`MediaLibraryService`) |
| **CarLearn Studio** | Python 3.12 (uv), läuft lokal auf dem PC: GitHub Copilot SDK, eigener Crawler, Pillow-Visuals, Offline-TTS (sherpa-onnx + Piper), MP3 mit LAME |
| **PC-App** | [CarLearn Studio für Windows](docs/desktop.md): React + pywebview/WebView2, lokale Pipeline, Fortschritt, Entwürfe, Tresor-Anmeldung, Bibliothek und HTTPS-Kopplung |
| **Hermes-Plugin** | Agent-Integration auf dem Raspberry Pi; Orchestrierung statt rechenintensiver Hörkursproduktion |
| **Schnittstelle** | Lernpaket `.clpkg`: ZIP mit Manifest, MP3s, PNGs, Cues und Signatur ([Format](docs/package-format.md)) |
| **Server-Dienste** | keine, außer dem KI-Modell über GitHub Copilot ([ADR 002](docs/adr/002-local-python-studio.md)) |

## Funktionen

- **Player:** Geschwindigkeit 0,8–2×, ±15 s, Sleep-Timer, Lesezeichen, „Passage wiederholen“. Visuals blenden sich synchron ein, die Timeline zeigt Marker für jedes Visual, ein Tipp öffnet das Visual im Vollbild. Untertitel zeigen das aktuelle Segment.
- **Android Auto:** Browse-Baum *Weiterhören → Kurse → Kapitel*. Das Cover wechselt je Cue, Sprachsuche läuft über `onPlayFromSearch`, dazu kommen Custom Actions ([Details](docs/android-auto.md)).
- **Bibliothek:** Kurse mit Fortschritt. Die Karte „Weiterhören“ springt dorthin, wo du aufgehört hast. Ein Datei-Import nimmt `.clpkg`-Pakete entgegen.
- **Offline-first:** Nach dem Import braucht die App kein Netz.
- **Sicher:** Pakete gelten als untrusted. Der Import prüft auf Zip-Slip und Zip-Bombs, verlangt SHA-256 für jede Datei und validiert das Schema strikt. Markup in Texten wird abgelehnt.

Ein Beispielkurs liegt der App bei: der **AB-730-Auszug** „KI im Arbeitsalltag“ mit 4 Kapiteln (rund 2,5 Minuten), 17 Segmenten und 13 Visuals, erzeugt mit [`tools/sample`](tools/sample/README.md).

## Schnellstart

Voraussetzungen: JDK 21, Android SDK mit Platform 37, für Studio zusätzlich [uv](https://docs.astral.sh/uv/).

```powershell
# App bauen, testen, prüfen
.\gradlew.bat assembleDebug testDebugUnitTest test ktlintCheck lintDebug koverVerify

# Auf Gerät/Emulator installieren
.\gradlew.bat :app:installDebug

# CarLearn Studio (CLI)
cd studio; uv sync; uv run carlearn-studio --help; uv run pytest
```

Für die benutzerfreundliche Kurserzeugung die [Windows-PC-App](docs/desktop.md)
verwenden. Android spielt offline ab; Hermes automatisiert Agent-Aufgaben auf dem
Pi. Lange TTS-Aufträge gehören auf den PC, nicht auf den Raspberry Pi.

```powershell
# Vom Repository-Stamm: Windows-PC-App
Set-Location desktop
npm ci
npm run build
uv sync --locked
uv run carlearn-desktop
```

Für den Test in Android Auto siehe die [DHU-Anleitung](docs/android-auto.md#test-mit-der-desktop-head-unit-dhu).

## Projektstruktur

```
app/                 Handy-App: Navigation, Theme, Manifest, Android-Auto-Deklaration
core/model           Paketformat v1: Datenmodell und strenger ManifestParser
core/data            Sicherer .clpkg-Import, Kurs-Repository, Hörfortschritt
core/playback        Media3-Service, Browse-Baum, Cue-Engine, Artwork-Provider
core/studio          Pairing mit CarLearn Studio (QR-Payload, Pinning)
core/designsystem    Farben, Typografie (Atkinson Hyperlegible), Komponenten
feature/library      Bibliothek
feature/player       Player mit Visual-Sync
studio/              CarLearn Studio (Python, uv)
desktop/             Windows-PC-App (React, pywebview; nutzt studio/ als Bibliothek)
tools/sample/        Generator für das Beispielpaket
docs/                Plan, Architektur, ADRs, Design-Assets
```

## Dokumentation

[Projektplan](docs/plan.md) · [Architektur](docs/architecture.md) · [Content-Pipeline](docs/content-pipeline.md) · [Paketformat](docs/package-format.md) · [Android Auto](docs/android-auto.md) · [Studio](docs/studio.md) · [Release](docs/release.md) · [Datenschutz](docs/privacy.md) · [Design](docs/design/README.md) · [Security](SECURITY.md) · [Mitwirken](CONTRIBUTING.md) · ADRs [001](docs/adr/001-tech-stack.md) [002](docs/adr/002-local-python-studio.md) [003](docs/adr/003-visuals-in-car.md) [004](docs/adr/004-offline-tts-mp3.md)

[Windows-PC-App: Installation und Bedienung](docs/desktop.md) ·
[ADR 005: Desktop-Architektur](docs/adr/005-windows-desktop.md)

## Lizenzhinweise

Die Lerninhalte von Microsoft Learn stehen unter CC BY 4.0. CarLearn-Pakete nennen Quelle und Lizenz und sind nur für den privaten Gebrauch gedacht. Der Beispielkurs ist eine eigene Zusammenfassung in eigenen Worten. Die Stimme *Thorsten* (Piper, `de_DE-thorsten-high`) steht unter CC0. Die Schrift Atkinson Hyperlegible steht unter der SIL Open Font License.
