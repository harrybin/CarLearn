# ADR 002 – Local Python pipeline without server services ("CarLearn Studio")

- Status: Accepted
- Date: 2026-12-06
- Supersedes: earlier plan for a .NET 10 backend on Azure

## Context

User decision of 06.12.2026: *"Use no server services except the AI model via GH Copilot. TTS and MP3 creation must be done in our own code. Consider Python, TypeScript or anything else that can do this."*

The pipeline has to crawl Learn pages, process them with the GitHub Copilot SDK, render visuals, synthesize speech, encode MP3 and build a signed `.clpkg`. The Copilot SDK requires the Copilot CLI as its runtime (Node-based) and is intended for desktop operating systems.

## Options

| Criterion | Python 3.12 (uv) on the PC | TypeScript/Node on the PC | Kotlin directly on the phone |
|---|---|---|---|
| GitHub Copilot SDK | Official package `github-copilot-sdk` | Official package | **Does not run on Android** (no Copilot CLI) |
| Offline TTS | sherpa-onnx (wheels for Win/Linux/macOS), Piper voices | sherpa-onnx-node available, less widespread | sherpa-onnx AAR possible, but battery/heat/runtime for hours of audio |
| MP3 (LAME) | `lameenc` (wheels, no ffmpeg needed) | WASM/native add-ons, more maintenance | Android has no MP3 encoder; LAME via NDK |
| Images | Pillow, mature | `sharp`/canvas, native dependencies | Android Canvas possible |
| Tests/types | pytest, mypy strict, ruff | vitest, tsc | JUnit |
| Distribution | Wheel, optional PyInstaller EXE | npm/pkg | Part of the app |

## Decision

**CarLearn Studio in Python 3.12 with uv under `studio/`.** Studio runs locally on the user's PC (default: Windows on the same Wi-Fi) and is the only place where an external service is used: the AI model via the GitHub Copilot SDK. Crawler (`httpx`, allowlist `learn.microsoft.com`), visual renderer (Pillow, visuals as JSON), TTS (ADR 004), MP3 and package building (Ed25519 signature) are our own code.

The app connects via QR pairing on the local Wi-Fi (self-signed certificate, fingerprint pinning, pairing token in the Android Keystore), sends the URL and downloads the finished package. In addition, there is file import for `.clpkg`.

## Consequences

- No `backend/`, no Azure (Speech, Container Apps, Key Vault), no BYOK provider in the app.
- Gradle module `core:studio` (instead of `core:ai`): pairing, job, progress, download.
- CI: `studio-ci.yml` (uv, ruff, mypy strict, pytest with fake Copilot; matrix Windows/Linux/macOS), CodeQL for Kotlin + Python, `release-studio.yml`.
- Without a running PC, no new course can be generated; existing packages work fully offline.
