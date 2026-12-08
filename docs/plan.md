# LearnOnTheRoad – Project plan

> Certification learning on the phone and in the car: AI turns learning content from a URL into audiobook chapters (MP3) with time-linked visualizations. LearnOnTheRoad is a phone-first Android learning app; Android Auto is optional.

As of: 08.12.2026 · Repo: `harrybin/LearnOnTheRoad`

> **Guardrail (user decision 06.12.2026):** No server services except the AI model via GitHub Copilot. TTS and MP3 creation are done in our own code. No .NET backend, no Azure, no BYOK provider.

## 1. Tech stack decision
See ADR 001, 002 and 004.
- **App:** Kotlin + Jetpack Compose + Media3 (MediaLibraryService, Android Auto media app).
- **LearnOnTheRoad Studio:** Python 3.12 (uv) under `studio/`, runs locally on the user's PC (Windows, same Wi-Fi). Uses the GitHub Copilot SDK (`github-copilot-sdk`) as the only external service. The SDK requires the Copilot CLI as its runtime and does not run on Android, hence the PC.
- **TTS:** sherpa-onnx + Piper voice `de_DE-thorsten-high` (CC0), fully offline (ADR 004).
- **MP3:** `lameenc` (LAME) + `mutagen` for ID3 chapters.
- **Connection app ↔ Studio:** pairing via QR code on the local Wi-Fi; additionally file import of `.clpkg`.

## 2. Architecture
```mermaid
flowchart LR
  U[Phone app<br/>Compose UI] -->|QR pairing + URL| ST[LearnOnTheRoad Studio<br/>Python, local PC]
  ST --> CR[Crawler<br/>httpx, allowlist]
  CR --> AI[AI processing<br/>GitHub Copilot SDK]
  AI --> VIS[Visuals as JSON<br/>Pillow renderer]
  AI --> TTS[Offline TTS<br/>sherpa-onnx + Piper]
  TTS --> MP3[MP3<br/>lameenc + ID3 chapters]
  MP3 --> PKG[Learning package .clpkg<br/>Ed25519-signed]
  VIS --> PKG
  PKG -->|Wi-Fi download or file| U
  U --> DB[(Room DB +<br/>local files)]
  DB --> MS[Media3<br/>MediaLibraryService]
  MS --> AA[Android Auto<br/>media template]
  MS --> PH[Phone player<br/>with visual sync]
```

| Module | Content |
|---|---|
| `app` | Compose UI (phone), navigation, theme, settings |
| `core:model` | Data model: course, chapter, segment, visual, cue; manifest parser |
| `core:data` | Room, package import, download (WorkManager), repositories |
| `core:studio` | Studio connection: QR pairing, send job, progress, package download |
| `core:playback` | Media3 `ExoPlayer` and `MediaLibraryService`, cue engine |
| `core:designsystem` | Material 3 theme, colors, typography |
| `feature:*` | `library`, `import`, `player`, `settings`, `quiz` (later) |
| `studio/` | Python package `learnontheroad_studio`: crawler, Copilot SDK, visual renderer, TTS, MP3, package builder, local HTTPS server |

## 3. Content pipeline in Studio (URL → audiobook + visuals)
1. **Capture:** parse the certification page (e.g. AB-730) with our own crawler (`httpx`, allowlist `learn.microsoft.com`): learning paths, modules, units, "Skills measured" with weighting. Learn Catalog API preferred, HTML parsing as fallback, respect robots.txt and rate limits.
2. **Structure (AI, GitHub Copilot SDK):** one chapter per unit with narration suitable for listening (no tables, abbreviations spelled out on first use, short sentences, summary + 3 key takeaways). Output validated against a JSON schema (Pydantic).
3. **Visualizations:** per section, `visuals[]` as a **JSON description** (flow diagram, term card, comparison table, original image with attribution). Our own renderer with Pillow generates PNGs: full screen for the phone and a "driving visual" (square, high contrast, ≤ 6 words) for Android Auto. No Mermaid CLI, no HTML/JS.
4. **Link:** every paragraph gets a `segmentId`; visuals reference `segmentId`s.
5. **Voice (offline):** sherpa-onnx + Piper `de_DE-thorsten-high` synthesizes **segment by segment**; the timestamps follow exactly from the sample count (`startMs = Σ samples / sampleRate`). Short pauses between segments. MP3 via `lameenc` (24 kHz, mono, 64 kbit/s), ID3 chapters (CHAP/CTOC) via `mutagen`. → **Cues** `{ visualId, startMs, endMs }`.
6. **Package:** `course.clpkg` (ZIP): `manifest.json` (format version, source, SHA-256 per file), `chapters/*.mp3`, `visuals/*.png`, `cues.json`, `signature.ed25519`. Versioned, delta updates later.

Offline-first: after the download, no network is needed in the car.

## 4. App features
### Phone
- **Onboarding:** start Studio on the PC; the app scans the QR code (address, certificate fingerprint, pairing token). Token in the Android Keystore; connection test.
- **Import:** enter a URL or use the share sheet → send to Studio; preview (modules, estimated listening time); generation progress (WorkManager + notification); package download over Wi-Fi. Alternatively import a `.clpkg` file (Storage Access Framework).
- **Library:** courses with progress, chapter list, download status.
- **Player:** speed 0.8–2×, ±15 s, sleep timer; **visuals faded in in sync**; timeline with visual markers; a tap opens the visual full screen.
- **Review:** key takeaways and bookmarks, which can be set in the car by voice command or button.

### Android Auto (media app)
- Browse tree: Continue listening → Courses → Chapters.
- **Visuals in the car:** freely designed screens are not allowed. The **media session artwork** changes to match the current cue ("driving visual": high contrast, large font, max. ~6 words). Full diagram on the phone or when parked (ADR 003).
- Voice control via `onPlayFromSearch` ("Hey Google, spiele Kapitel 3 in LearnOnTheRoad").
- Custom actions: bookmark, "Repeat key takeaway", 15 s back.
- The DHU test (Desktop Head Unit) is part of the Definition of Done.

## 5. Design and branding
- **Logo:** use an open book with a blue audio wave everywhere, retaining the grey disc and blue/grey/black palette with `#27BBED` accent ([ADR 006](adr/006-learnontheroad-rename.md)). Outside the disc is transparent, including the Play 512 PNG, by the user's final explicit choice rather than the usual full-bleed recommendation. Android adaptive icons necessarily retain a platform-controlled opaque background; their foreground is transparent outside the disc. The harrybin logo remains a style reference only (`docs/design/reference-harrybin-logo.svg`).
- **Colors:** blue `#27BBED` as the only accent; black/anthracite/gray (`#06080E`, `#0C0E16`, `#1A1B24`, `#30313D`) as surfaces, light texts (`#E8EAF0`), white optional. Dark mode default, matching light scheme; errors stay red. Material 3 with a custom scheme instead of dynamic color.
- **Typography:** Atkinson Hyperlegible or Inter.
- **Artifacts:** `docs/design/` with concept screens, logo SVGs, feature graphic 1024×500, screenshots phone + car, style prompt.

## 6. Quality and tests
| Level | Tool | Content |
|---|---|---|
| Unit (app) | JUnit5, Turbine, MockK | Cue engine, manifest parser, package import, repositories |
| UI | Compose UI Test, Roborazzi | Player, library, settings, dark/light |
| Playback | Media3 `TestPlayerRunHelper` | Browse tree, artwork change, search |
| Android Auto | DHU + checklist | Driver distraction rules |
| Studio | pytest, fake Copilot, HTML fixtures | Crawler, schema validation, visual renderer, TTS timestamps, MP3/ID3, signature |
| Integration | manual run against AB-730 (Studio) | Detect changes to Learn pages |
| Static | detekt, ktlint, Android Lint, ruff, mypy strict | Enforced in CI |

Goal: ≥ 80 % coverage in `core:*` and `learnontheroad_studio`, cue engine 100 %.

## 7. Security and privacy
- Pairing token in the Android Keystore (EncryptedDataStore), never in the repo or logs. Studio stores the Copilot login via the Copilot CLI, not itself.
- App ↔ Studio only via HTTPS on the local Wi-Fi: self-signed certificate, **fingerprint pinning** from the QR code, one-time pairing token, Studio binds only to private address ranges. Otherwise no cleartext (`network_security_config`).
- Signed `.clpkg` (Ed25519, public key transferred during pairing); on import zip slip protection, size, count and file type limits, SHA-256 check per file.
- AI guardrails: crawled content is untrusted (prompt injection), strict output schema, visuals only as JSON → own renderer, no HTML/JS.
- Studio crawler: SSRF protection via domain allowlist (`learn.microsoft.com`), rate limit, robots.txt.
- Supply chain: Dependabot (Gradle, pip/uv, Actions), CodeQL (Kotlin + Python), secret scanning + push protection, Gradle dependency verification, `uv.lock`, R8, signed AAB.
- Microsoft Learn content (CC BY 4.0) with attribution, private use only.
- Play data safety: no tracking, no servers; privacy policy `docs/privacy.md` via GitHub Pages.

## 8. CI/CD (GitHub Actions)
| Workflow | Trigger | Steps |
|---|---|---|
| `android-ci.yml` | PR, push `main` | JDK 21, Gradle cache, Lint/detekt/ktlint, unit + screenshot tests, debug APK artifact |
| `studio-ci.yml` | PR, push (`studio/**`) | uv, ruff, mypy strict, pytest with fake Copilot and fixtures; matrix Windows/Linux/macOS |
| `codeql.yml` | PR, weekly | Kotlin + Python |
| `release-android.yml` | `workflow_dispatch` (bump, track, play_status, test_only, release_notes, build_only) | Next version + tag, signed AAB, Play test track (default **internal**; skipped cleanly without service account) + GitHub pre-release, production promotion after approval |
| `release-studio.yml` | Tag `studio-v*` | Build wheel, optional PyInstaller EXE (Windows), GitHub release |

Android: `versionName` `X.Y.Z` and `versionCode` `X*1000000 + Y*10000 + Z*100` from `tools/release/next_version.py` (see docs/release.md).

## 9. Google Play test app
1. Use the existing Play Console app (`harrybin.carlearn`); update its displayed name to "LearnOnTheRoad" only after merge and authorization ([release](release.md), [ADR 006](adr/006-learnontheroad-rename.md)).
2. Play App Signing; secrets `PLAY_UPLOAD_KEYSTORE`, `PLAY_SERVICE_ACCOUNT_JSON`.
3. Internal testing (≤ 100 testers via e-mail list).
4. Declare the media app (`automotive_app_desc.xml`, `MediaLibraryService` intent filter); Android Auto developer setting "Unknown sources" for tests; Android Auto quality review for closed/production.
5. Store listing de/en, data safety, content rating, privacy URL.
6. Then closed testing and possibly production.

## 10. Documentation
README (banner, features, screenshots, installation); `docs/architecture.md`, `docs/content-pipeline.md`, `docs/package-format.md`, `docs/android-auto.md`, `docs/studio.md`, `docs/release.md`, `docs/privacy.md`, `SECURITY.md`, `CONTRIBUTING.md`; `.github/copilot-instructions.md`, `.github/skills/` (android-security-review, devcontainer, ai-guardrails, play-release-setup); ADRs `docs/adr/` 001 tech stack, 002 local Python pipeline without server services, 003 visuals in the car, 004 offline TTS sherpa-onnx/Piper + MP3 with LAME.

## 11. Roadmap
| # | Milestone | Result |
|---|---|---|
| M0 | Foundation | Gradle project, modules, theme/logo, CI (lint + tests), Studio scaffold (uv, CLI stub, ruff/mypy, test), docs scaffold, ADRs |
| M1 | Player + Auto | Media3 player with sample package (AB-730 excerpt), cue engine, visual sync on the phone, Android Auto browse + artwork change, DHU test |
| M2 | Studio pipeline | Python: crawler, Copilot SDK, Pillow visuals, sherpa-onnx/Piper TTS, lameenc MP3, Ed25519-signed `.clpkg` |
| M3 | Import in app | QR pairing with Studio, URL job, progress, Wi-Fi download, file import, library |
| M4 | Release | Signing, Play internal testing, store assets, privacy, security review, Studio release |
| M5 | Learning+ | Voice quiz, review schedule, multiple certifications/languages |

M1 before M2: the listening experience in the car is the biggest risk and is validated early with a hand-built package.

## 12. Open decisions (defaults)
| Question | Default |
|---|---|
| Where the pipeline runs | LearnOnTheRoad Studio on the user's Windows PC on the same Wi-Fi |
| AI model | GitHub Copilot via the Copilot SDK (only external service) |
| TTS | sherpa-onnx + Piper `de_DE-thorsten-high` (CC0), offline |
| Audio format | MP3, 24 kHz, mono, 64 kbit/s, ID3 chapters |
| Audiobook language | German |
| Play developer account | The same as for Alfather |
