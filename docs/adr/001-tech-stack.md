# ADR 001 – Tech stack for CarLearn (Android Auto app)

- Status: Accepted
- Date: 2026-12-06

## Context

CarLearn is a learning app used in the car via Android Auto: audio lessons with synchronized visuals (cues/artwork). User preference: React or .NET, if viable for Android Auto; otherwise the team decides.

Android Auto only allows third-party apps in fixed categories. **Media** fits CarLearn: the app provides a `MediaLibraryService`, and Android Auto renders the UI itself. The Car App Library (templates) is only open to approved categories (navigation, POI, IoT, messaging …) – learning/quiz apps are not among them.

## Options

1. **Native Kotlin** + Jetpack Compose + AndroidX Media3
2. **React Native** + native Kotlin module for MediaBrowserService/Media3 or Car App Library
3. **.NET MAUI** + Android bindings for Media3/Car App Library

## Evaluation

| Criterion | Kotlin + Media3 | React Native + Kotlin module | .NET MAUI + bindings |
|---|---|---|---|
| Android Auto support | First-class, Media3 is Google's reference | No official support; the Auto core (service, session, browse tree, player) has to be written in Kotlin anyway and runs in the background without a JS runtime | No maintained official Media3/Car App bindings; custom bindings across AndroidX versions are error-prone |
| Architecture | One stack, one language | Two runtimes + bridge, playback/cue state synchronized over the bridge | C# + Java/Kotlin interop, debugging across the interop boundary |
| CI | Gradle + GitHub Actions, fast, standard | Node + Metro + Gradle, more toolchain | `maui-android` workload + Android SDK, slow builds |
| Testability | JUnit for the cue engine, Robolectric, Media3 test utils, Compose UI tests, Desktop Head Unit | JS tests only for UI; the Auto core still needs Kotlin tests → duplicate infrastructure | xUnit for C# logic; media/Auto part hardly testable in isolation because of bindings |
| Play release / Auto review | AAB via Gradle, `automotive_app_desc.xml`, media category – Google's review checklist refers to exactly these APIs | Possible, but the review checks the native service behavior in the Kotlin module; RN only adds bundle size and startup time | Possible (AAB via `dotnet publish`), but Auto conformance depends on self-maintained bindings → high risk of review rejections and with AndroidX updates |

## Decision

**React Native: rejected. .NET MAUI: rejected. The app is developed natively in Kotlin with Jetpack Compose and AndroidX Media3 (Android Auto media app).**

In both cross-platform variants, the Auto-relevant core would still have to be written natively in Kotlin; the cross-platform part would only add an extra runtime, bridge, toolchain and test infrastructure.

The content pipeline runs **locally in Python (CarLearn Studio) with the GitHub Copilot SDK**, see ADR 002. It generates lessons and cue packages.

## Consequences

- Gradle multi-module project (app, playback, cue engine, design system).
- Pipeline runs locally in Python (Studio), see ADR 002; no .NET backend, no server services except the AI model via GitHub Copilot.
- CI: `android-ci`, `studio-ci`, `codeql`.
- **`.clpkg`** is the versioned interface between Studio and the Kotlin app.
- iOS/CarPlay is not part of this decision and will be covered in a separate ADR if needed.
