# Architektur

```mermaid
flowchart LR
  subgraph PC["PC im WLAN: CarLearn Studio (Python)"]
    CR[Crawler<br/>Allowlist learn.microsoft.com] --> AI[GitHub Copilot SDK<br/>Sprechtext + Visual-JSON]
    AI --> VIS[Pillow-Renderer<br/>Handy- + Driving-PNG]
    AI --> TTS[sherpa-onnx + Piper<br/>segmentweise]
    TTS --> MP3[LAME 24 kHz mono 64 kbit/s<br/>+ ID3-Kapitel]
    VIS --> PKG[.clpkg<br/>Ed25519-signiert]
    MP3 --> PKG
  end
  subgraph Phone["Android-Handy: CarLearn App (Kotlin)"]
    ST[core:studio<br/>Pairing + Auftrag] --> IMP[core:data<br/>PackageImporter]
    FILE[Datei-Import SAF] --> IMP
    IMP --> REPO[(Kurse auf Disk<br/>+ Fortschritt)]
    REPO --> SVC[core:playback<br/>MediaLibraryService]
    SVC --> CUE[CueEngine]
    SVC --> ART[ArtworkProvider<br/>content://…artwork]
    SVC --> UI[feature:player / library<br/>Compose]
  end
  PKG -- "HTTPS im LAN, Zertifikat gepinnt" --> ST
  SVC --> AA[Android Auto<br/>Media-Vorlage]
  ART --> AA
```

## Module und Abhängigkeiten

```mermaid
flowchart TD
  app --> fl[feature:library] & fp[feature:player] & pb[core:playback] & ds[core:designsystem] & st[core:studio]
  fl --> pb & ds
  fp --> pb & ds
  pb --> data[core:data]
  data --> model[core:model]
  st --> model
```

| Modul | Typ | Verantwortung |
|---|---|---|
| `core:model` | JVM | Paketformat v1 (`CourseManifest`, `Chapter`, `Segment`, `Visual`, `Cue`) und `ManifestParser`, der Paketinhalte als untrusted behandelt |
| `core:data` | Android-Lib | `PackageImporter` (staging → atomar), `CourseRepository` (Disk-Scan, `StateFlow`), `ListeningStore` (Fortschritt + Lesezeichen) |
| `core:playback` | Android-Lib | `CueEngine` (rein, 100 % getestet), `BrowseTree` (Auto-Browse-IDs, Suche), `CarLearnPlaybackService` (Media3), `ArtworkProvider`, `CarLearnGraph` (manuelle DI) |
| `core:studio` | Android-Lib | `PairingPayload` (QR-URI `carlearn://pair?host=&port=&fp=&token=`). Der Netz-Client folgt in M3 |
| `core:designsystem` | Android-Lib | Farbschema Blau auf Schwarz/Anthrazit/Grau (harrybin-Logo); Atkinson Hyperlegible; gemeinsame Komponenten |
| `feature:library` | Android-Lib | Bibliothek, „Weiterhören“, Import-FAB |
| `feature:player` | Android-Lib | `PlayerViewModel` (MediaController + Cue-Polling) und `PlayerScreen` |
| `app` | App | `MainActivity`, Manifest (Service, Auto-Metadaten, Media-Suche), Signierung, R8 |

## Laufzeit

1. Beim ersten Start legt `CarLearnGraph` das beiliegende `assets/packages/ab730.clpkg` an und importiert es. Danach liest das `CourseRepository` alle Kurse aus `filesDir/courses/<id>/`.
2. Der `CarLearnPlaybackService` stellt die `MediaLibrarySession` bereit. Handy-UI und Android Auto sind **Controller derselben Session** und teilen sich Zustand und Position.
3. Ein Ticker (250 ms) fragt die Position ab. `CueEngine.activeCue(position)` liefert das aktive Visual. Wenn es wechselt, setzt der Service das Artwork der Session auf `drivingImage` (Auto) neu. Der Handy-Player zeigt dazu das vollständige `image`.
4. Alle 5 s und beim Pausieren speichert der `ListeningStore` die Position. Daraus speist sich „Weiterhören“.

## Wichtige Entscheidungen

- [ADR 001](adr/001-tech-stack.md): natives Kotlin mit Media3 statt React Native oder MAUI.
- [ADR 002](adr/002-local-python-studio.md): lokales Python-Studio, kein Server außer Copilot.
- [ADR 003](adr/003-visuals-in-car.md): Visuals im Auto nur als Session-Artwork.
- [ADR 004](adr/004-offline-tts-mp3.md): Offline-TTS mit Piper, MP3 mit LAME.
- compileSdk 37 ist nötig, weil Compose BOM 2026.09 / Compose 1.12 das voraussetzt. targetSdk bleibt 36.
- DI erfolgt manuell (`CarLearnGraph`) statt mit Hilt, um den Build bei wenigen Abhängigkeiten schlank zu halten.
