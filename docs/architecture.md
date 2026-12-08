# Architecture

## Three products, one package pipeline

| Product | When to use? | Responsibility |
|---|---|---|
| Android app (`harrybin.carlearn`) | Learning on the phone and in Android Auto | Import packages, play offline, visuals and listening progress |
| Hermes agent plugin (own Docker host) | Optional agent-driven automation | Orchestrate jobs; avoid hours-long TTS on low-power hosts |
| [Windows PC app LearnOnTheRoad Studio](desktop.md) | Create courses in a user-friendly way and transfer them to the phone | React UI, secure Copilot sign-in, local Python worker, library, QR/HTTPS |

The PC app lives in `desktop/` and uses the public library function
`learnontheroad_studio.pipeline.build_package` (source code under `studio/src/`).
CLI, Hermes integration and desktop use the same pipeline; there is no duplicated
TTS/crawler implementation. The Hermes plugin is integrated separately; the
desktop app does not require it. A test on the Hermes host that reached only 64 % after 90 minutes
justifies moving the CPU-intensive production to the Windows PC.

The local React UI talks to Python through a narrow pywebview bridge.
An isolated worker generates the course; only finished packages are offered.
Wi-Fi sharing is optional and off by default. There is still no
backend or cloud TTS service ([ADR 005](adr/005-windows-desktop.md)).

```mermaid
flowchart LR
  subgraph PC["PC on Wi-Fi: LearnOnTheRoad Studio (Python)"]
    CR[Crawler<br/>Allowlist learn.microsoft.com] --> AI[GitHub Copilot SDK<br/>narration + visual JSON]
    AI --> VIS[Pillow renderer<br/>phone + driving PNG]
    AI --> TTS[sherpa-onnx + Piper<br/>per segment]
    TTS --> MP3[LAME 24 kHz mono 64 kbit/s<br/>+ ID3 chapters]
    VIS --> PKG[.clpkg<br/>Ed25519-signed]
    MP3 --> PKG
  end
  subgraph Phone["Android phone: LearnOnTheRoad app (Kotlin)"]
    ST[core:studio<br/>pairing + job] --> IMP[core:data<br/>PackageImporter]
    FILE[File import SAF] --> IMP
    IMP --> REPO[(Courses on disk<br/>+ progress)]
    REPO --> SVC[core:playback<br/>MediaLibraryService]
    SVC --> CUE[CueEngine]
    SVC --> ART[ArtworkProvider<br/>content://…artwork]
    SVC --> UI[feature:player / library<br/>Compose]
  end
  PKG -- "HTTPS on the LAN, certificate pinned" --> ST
  SVC --> AA[Android Auto<br/>media template]
  ART --> AA
```

## Modules and dependencies

```mermaid
flowchart TD
  app --> fl[feature:library] & fp[feature:player] & pb[core:playback] & ds[core:designsystem] & st[core:studio]
  fl --> pb & ds
  fp --> pb & ds
  pb --> data[core:data]
  data --> model[core:model]
  st --> model
```

| Module | Type | Responsibility |
|---|---|---|
| `core:model` | JVM | Package format v1 (`CourseManifest`, `Chapter`, `Segment`, `Visual`, `Cue`) and `ManifestParser`, which treats package content as untrusted |
| `core:data` | Android lib | `PackageImporter` (staging → atomic), `CourseRepository` (disk scan, `StateFlow`), `ListeningStore` (progress + bookmarks) |
| `core:playback` | Android lib | `CueEngine` (pure, 100 % tested), `BrowseTree` (Auto browse IDs, search), `LearnOnTheRoadPlaybackService` (Media3), `ArtworkProvider`, `LearnOnTheRoadGraph` (manual DI) |
| `core:studio` | Android lib | `PairingPayload` (QR URI `carlearn://pair?host=&port=&fp=&token=`). The network client follows in M3 |
| `core:designsystem` | Android lib | Color scheme blue on black/anthracite/gray (harrybin logo); Atkinson Hyperlegible; shared components |
| `feature:library` | Android lib | Library, **Continue listening** ("Weiterhören"), import FAB |
| `feature:player` | Android lib | `PlayerViewModel` (MediaController + cue polling) and `PlayerScreen` |
| `app` | App | `MainActivity`, manifest (service, Auto metadata, media search), signing, R8 |

## Runtime

1. On first start, `LearnOnTheRoadGraph` creates the bundled `assets/packages/ab730.clpkg` and imports it. After that, the `CourseRepository` reads all courses from `filesDir/courses/<id>/`.
2. The `LearnOnTheRoadPlaybackService` provides the `MediaLibrarySession`. Phone UI and Android Auto are **controllers of the same session** and share state and position.
3. A ticker (250 ms) polls the position. `CueEngine.activeCue(position)` returns the active visual. When it changes, the service resets the session artwork to `drivingImage` (Auto). The phone player additionally shows the full `image`.
4. Every 5 s and on pause, the `ListeningStore` saves the position. "Continue listening" is fed from it.

## Key decisions

- [ADR 001](adr/001-tech-stack.md): native Kotlin with Media3 instead of React Native or MAUI.
- [ADR 002](adr/002-local-python-studio.md): local Python studio, no server except Copilot.
- [ADR 003](adr/003-visuals-in-car.md): visuals in the car only as session artwork.
- [ADR 004](adr/004-offline-tts-mp3.md): offline TTS with Piper, MP3 with LAME.
- [ADR 005](adr/005-windows-desktop.md): Windows PC app with React and pywebview.
- compileSdk 37.1 is required by Compose BOM 2026.12 / Compose 1.13. targetSdk stays at 36 and minSdk at 26.
- Kotlin stays at 2.4.21 until stable CodeQL supports 2.5; remove the narrow Dependabot 2.5.x ignore once CodeQL >= 2.27.8 is available ([upstream](https://github.com/github/codeql/issues/23167)).
- DI is manual (`LearnOnTheRoadGraph`) instead of Hilt, to keep the build lean with few dependencies.
