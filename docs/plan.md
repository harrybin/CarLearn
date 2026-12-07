# CarLearn – Projektplan

> Zertifikats-Lernen im Auto: Lerninhalte aus einer URL werden mit KI zu Hörbuch-Kapiteln (MP3) mit zeitlich verknüpften Visualisierungen. Die App läuft auf dem Handy und ist für Android Auto optimiert.

Stand: 06.12.2026 · Repo: `harrybin/CarLearn`

> **Leitplanke (Nutzerentscheidung 06.12.2026):** Keine Serverdienste außer dem KI-Modell über GitHub Copilot. TTS und MP3-Erstellung erfolgen in eigenem Code. Kein .NET-Backend, kein Azure, kein BYOK-Provider.

## 1. Tech-Stack-Entscheidung
Siehe ADR 001, 002 und 004.
- **App:** Kotlin + Jetpack Compose + Media3 (MediaLibraryService, Android-Auto-Media-App).
- **CarLearn Studio:** Python 3.12 (uv) unter `studio/`, läuft lokal auf dem PC des Nutzers (Windows, selbes WLAN). Nutzt das GitHub Copilot SDK (`github-copilot-sdk`) als einzigen externen Dienst. Das SDK braucht die Copilot CLI als Laufzeit und läuft nicht auf Android, daher der PC.
- **TTS:** sherpa-onnx + Piper-Stimme `de_DE-thorsten-high` (CC0), komplett offline (ADR 004).
- **MP3:** `lameenc` (LAME) + `mutagen` für ID3-Kapitel.
- **Verbindung App ↔ Studio:** Pairing per QR-Code im lokalen WLAN; zusätzlich Datei-Import von `.clpkg`.

## 2. Architektur
```mermaid
flowchart LR
  U[Handy-App<br/>Compose UI] -->|QR-Pairing + URL| ST[CarLearn Studio<br/>Python, lokaler PC]
  ST --> CR[Crawler<br/>httpx, Allowlist]
  CR --> AI[KI-Aufbereitung<br/>GitHub Copilot SDK]
  AI --> VIS[Visuals als JSON<br/>Pillow-Renderer]
  AI --> TTS[TTS offline<br/>sherpa-onnx + Piper]
  TTS --> MP3[MP3<br/>lameenc + ID3-Kapitel]
  MP3 --> PKG[Lernpaket .clpkg<br/>Ed25519-signiert]
  VIS --> PKG
  PKG -->|WLAN-Download oder Datei| U
  U --> DB[(Room DB +<br/>lokale Dateien)]
  DB --> MS[Media3<br/>MediaLibraryService]
  MS --> AA[Android Auto<br/>Media-Vorlage]
  MS --> PH[Handy-Player<br/>mit Visual-Sync]
```

| Modul | Inhalt |
|---|---|
| `app` | Compose UI (Handy), Navigation, Theme, Einstellungen |
| `core:model` | Datenmodell: Kurs, Kapitel, Segment, Visual, Cue; Manifest-Parser |
| `core:data` | Room, Paket-Import, Download (WorkManager), Repositories |
| `core:studio` | Studio-Anbindung: QR-Pairing, Auftrag senden, Fortschritt, Paket-Download |
| `core:playback` | Media3 `ExoPlayer` und `MediaLibraryService`, Cue-Engine |
| `core:designsystem` | Material-3-Theme, Farben, Typografie |
| `feature:*` | `library`, `import`, `player`, `settings`, `quiz` (später) |
| `studio/` | Python-Paket `carlearn_studio`: Crawler, Copilot SDK, Visual-Renderer, TTS, MP3, Paket-Builder, lokaler HTTPS-Server |

## 3. Content-Pipeline in Studio (URL → Hörbuch + Visuals)
1. **Erfassen:** Zertifikatsseite (z. B. AB-730) mit eigenem Crawler (`httpx`, Allowlist `learn.microsoft.com`) parsen: Lernpfade, Module, Units, „Skills measured“ mit Gewichtung. Learn Catalog API bevorzugt, HTML-Parsing als Fallback, robots.txt und Rate-Limits beachten.
2. **Strukturieren (KI, GitHub Copilot SDK):** Je Unit ein Kapitel mit hörtauglichem Sprechtext (keine Tabellen, Abkürzungen beim ersten Auftreten ausgeschrieben, kurze Sätze, Zusammenfassung + 3 Merksätze). Ausgabe JSON-Schema-validiert (Pydantic).
3. **Visualisierungen:** Pro Abschnitt `visuals[]` als **JSON-Beschreibung** (Ablaufdiagramm, Begriffskarte, Vergleichstabelle, Originalbild mit Quellenangabe). Eigener Renderer mit Pillow erzeugt PNGs: Vollbild für das Handy und „Driving Visual“ (quadratisch, kontrastreich, ≤ 6 Wörter) für Android Auto. Keine Mermaid-CLI, kein HTML/JS.
4. **Verknüpfen:** Jeder Absatz bekommt eine `segmentId`; Visuals referenzieren `segmentId`s.
5. **Vertonen (offline):** sherpa-onnx + Piper `de_DE-thorsten-high` synthetisiert **Segment für Segment**; die Zeitmarken ergeben sich exakt aus der Sample-Anzahl (`startMs = Σ samples / sampleRate`). Kurze Pausen zwischen Segmenten. MP3 per `lameenc` (24 kHz, mono, 64 kbit/s), ID3-Kapitel (CHAP/CTOC) per `mutagen`. → **Cues** `{ visualId, startMs, endMs }`.
6. **Paketieren:** `course.clpkg` (ZIP): `manifest.json` (Formatversion, Quelle, SHA-256 je Datei), `chapters/*.mp3`, `visuals/*.png`, `cues.json`, `signature.ed25519`. Versioniert, später Delta-Updates.

Offline-first: Nach dem Download ist im Auto kein Netz nötig.

## 4. App-Funktionen
### Handy
- **Onboarding:** Studio auf dem PC starten; App scannt den QR-Code (Adresse, Zertifikats-Fingerprint, Pairing-Token). Token im Android Keystore; Verbindungstest.
- **Import:** URL eingeben oder per Share-Sheet → an Studio senden; Vorschau (Module, geschätzte Hördauer); Fortschritt der Erzeugung (WorkManager + Benachrichtigung); Paket-Download im WLAN. Alternativ `.clpkg`-Datei importieren (Storage Access Framework).
- **Bibliothek:** Kurse mit Fortschritt, Kapitelliste, Download-Status.
- **Player:** Geschwindigkeit 0,8–2×, ±15 s, Sleep-Timer; **Visuals synchron eingeblendet**; Timeline mit Visual-Markern; Tipp öffnet Visual im Vollbild.
- **Wiederholen:** Merksätze und Lesezeichen, im Auto per Sprachbefehl oder Taste setzbar.

### Android Auto (Media-App)
- Browse-Baum: Weiterhören → Kurse → Kapitel.
- **Visuals im Auto:** Keine frei gestalteten Bildschirme erlaubt. Das **Artwork der Media-Session** wechselt passend zum aktuellen Cue („Driving Visual“: kontrastreich, große Schrift, max. ~6 Wörter). Volles Diagramm auf dem Handy bzw. beim Parken (ADR 003).
- Sprachsteuerung über `onPlayFromSearch` („Hey Google, spiele Kapitel 3 in CarLearn“).
- Custom Actions: Lesezeichen, „Merksatz wiederholen“, 15 s zurück.
- DHU-Test (Desktop Head Unit) ist Teil der Definition of Done.

## 5. Design und Branding
- **Logo:** Eigenes CarLearn-Logo im Stil des harrybin-Logos: Lenkrad mit blauer Audiowelle in der Nabe (Auto + Hörbuch), dunkle Verläufe, Schiefer-Flächen, Akzent `#27BBED`; erzeugt von `tools/brand/icons.py`. Das harrybin-Logo dient nur als Stilreferenz (`docs/design/reference-harrybin-logo.svg`). Adaptive Icon (Verlaufshintergrund + Motiv in der Safe-Zone) + monochromes Icon (Themed Icons, Android Auto) + Windows-ICO.
- **Farben:** Blau `#27BBED` als einziger Akzent; Schwarz/Anthrazit/Grau (`#06080E`, `#0C0E16`, `#1A1B24`, `#30313D`) als Flächen, helle Texte (`#E8EAF0`), Weiß optional. Dark Mode Standard, passendes Light-Schema; Fehler bleiben rot. Material 3 mit eigenem Schema statt Dynamic Color.
- **Typografie:** Atkinson Hyperlegible oder Inter.
- **Artefakte:** `docs/design/` mit Konzept-Screens, Logo-SVGs, Feature Graphic 1024×500, Screenshots Handy + Auto, Style-Prompt.

## 6. Qualität und Tests
| Ebene | Werkzeug | Inhalt |
|---|---|---|
| Unit (App) | JUnit5, Turbine, MockK | Cue-Engine, Manifest-Parser, Paket-Import, Repositories |
| UI | Compose UI Test, Roborazzi | Player, Bibliothek, Settings, Dark/Light |
| Playback | Media3 `TestPlayerRunHelper` | Browse-Baum, Artwork-Wechsel, Search |
| Android Auto | DHU + Checkliste | Driver-Distraction-Regeln |
| Studio | pytest, Fake-Copilot, HTML-Fixtures | Crawler, Schema-Validierung, Visual-Renderer, TTS-Zeitmarken, MP3/ID3, Signatur |
| Integration | manueller Lauf gegen AB-730 (Studio) | Änderungen an Learn-Seiten erkennen |
| Statik | detekt, ktlint, Android Lint, ruff, mypy strict | In CI erzwungen |

Ziel: ≥ 80 % Abdeckung in `core:*` und `carlearn_studio`, Cue-Engine 100 %.

## 7. Security und Datenschutz
- Pairing-Token im Android Keystore (EncryptedDataStore), nie in Repo oder Logs. Studio speichert das Copilot-Login über die Copilot CLI, nicht selbst.
- App ↔ Studio nur über HTTPS im lokalen WLAN: selbst-signiertes Zertifikat, **Fingerprint-Pinning** aus dem QR-Code, einmaliges Pairing-Token, Studio bindet nur an private Adressbereiche. Sonst kein Cleartext (`network_security_config`).
- Signierte `.clpkg` (Ed25519, Public Key beim Pairing übertragen); beim Import Zip-Slip-Schutz, Größen-, Anzahl- und Dateityp-Limits, SHA-256-Prüfung je Datei.
- KI-Guardrails: gecrawlte Inhalte sind untrusted (Prompt Injection), strenges Ausgabeschema, Visuals nur als JSON → eigener Renderer, kein HTML/JS.
- Studio-Crawler: SSRF-Schutz per Domain-Allowlist (`learn.microsoft.com`), Rate-Limit, robots.txt.
- Supply Chain: Dependabot (Gradle, pip/uv, Actions), CodeQL (Kotlin + Python), Secret Scanning + Push Protection, Gradle Dependency Verification, `uv.lock`, R8, signiertes AAB.
- Microsoft-Learn-Inhalte (CC BY 4.0) mit Quellenangabe, nur privater Gebrauch.
- Play Data Safety: kein Tracking, keine Server; Datenschutzerklärung `docs/privacy.md` über GitHub Pages.

## 8. CI/CD (GitHub Actions)
| Workflow | Trigger | Schritte |
|---|---|---|
| `android-ci.yml` | PR, push `main` | JDK 21, Gradle-Cache, Lint/detekt/ktlint, Unit- + Screenshot-Tests, Debug-APK-Artefakt |
| `studio-ci.yml` | PR, push (`studio/**`) | uv, ruff, mypy strict, pytest mit Fake-Copilot und Fixtures; Matrix Windows/Linux/macOS |
| `codeql.yml` | PR, wöchentlich | Kotlin + Python |
| `release-android.yml` | Tag `v*` | Signiertes AAB aus Secrets, Upload auf Play **Internal Testing**, GitHub Release mit APK |
| `release-studio.yml` | Tag `studio-v*` | Wheel bauen, optional PyInstaller-EXE (Windows), GitHub Release |

`versionCode` aus Run-Nummer, `versionName` aus Tag, automatische Release Notes.

## 9. Google Play Test-App
1. Play-Console-App „CarLearn“ anlegen (Developer-Account wie Alfather).
2. Play App Signing; Secrets `PLAY_UPLOAD_KEYSTORE`, `PLAY_SERVICE_ACCOUNT_JSON`.
3. Internal Testing (≤ 100 Tester per E-Mail-Liste).
4. Media-App deklarieren (`automotive_app_desc.xml`, `MediaLibraryService`-Intent-Filter); Android-Auto-Entwicklereinstellung „Unbekannte Quellen“ für Tests; für Closed/Production Android-Auto-Qualitätsprüfung.
5. Store-Listing de/en, Data Safety, Content Rating, Datenschutz-URL.
6. Danach Closed Testing und ggf. Production.

## 10. Dokumentation
README (Banner, Features, Screenshots, Installation); `docs/architecture.md`, `docs/content-pipeline.md`, `docs/package-format.md`, `docs/android-auto.md`, `docs/studio.md`, `docs/release.md`, `docs/privacy.md`, `SECURITY.md`, `CONTRIBUTING.md`; `.github/copilot-instructions.md`, `.github/skills/` (android-security-review, devcontainer, ai-guardrails, play-release-setup); ADRs `docs/adr/` 001 Tech-Stack, 002 Lokale Python-Pipeline ohne Server-Dienste, 003 Visuals im Auto, 004 Offline-TTS sherpa-onnx/Piper + MP3 mit LAME.

## 11. Roadmap
| # | Meilenstein | Ergebnis |
|---|---|---|
| M0 | Fundament | Gradle-Projekt, Module, Theme/Logo, CI (Lint+Tests), Studio-Gerüst (uv, CLI-Stub, ruff/mypy, Test), Docs-Gerüst, ADRs |
| M1 | Player + Auto | Media3-Player mit Beispiel-Paket (AB-730-Auszug), Cue-Engine, Visual-Sync am Handy, Android-Auto-Browse + Artwork-Wechsel, DHU-Test |
| M2 | Studio-Pipeline | Python: Crawler, Copilot SDK, Pillow-Visuals, sherpa-onnx/Piper-TTS, lameenc-MP3, Ed25519-signiertes `.clpkg` |
| M3 | Import in App | QR-Pairing mit Studio, URL-Auftrag, Fortschritt, WLAN-Download, Datei-Import, Bibliothek |
| M4 | Release | Signierung, Play Internal Testing, Store-Assets, Datenschutz, Security-Review, Studio-Release |
| M5 | Lernen+ | Quiz per Sprache, Wiederholungsplan, mehrere Zertifikate/Sprachen |

M1 vor M2: Das Hörerlebnis im Auto ist das größte Risiko und wird früh mit einem handgebauten Paket validiert.

## 12. Offene Entscheidungen (Defaults)
| Frage | Default |
|---|---|
| Ausführungsort der Pipeline | CarLearn Studio auf dem Windows-PC des Nutzers im selben WLAN |
| KI-Modell | GitHub Copilot über das Copilot SDK (einziger externer Dienst) |
| TTS | sherpa-onnx + Piper `de_DE-thorsten-high` (CC0), offline |
| Audioformat | MP3, 24 kHz, mono, 64 kbit/s, ID3-Kapitel |
| Sprache der Hörbücher | Deutsch |
| Play-Developer-Account | Derselbe wie für Alfather |
