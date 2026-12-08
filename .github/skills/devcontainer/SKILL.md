---
name: devcontainer
description: Set up or fix a reproducible development environment for LearnOnTheRoad (JDK 21, Android SDK 37, uv/Python 3.12) locally on Windows or in a devcontainer/Codespace. Use when builds fail due to toolchain issues or when creating .devcontainer/.
---

# Development environment (LearnOnTheRoad)

## Required toolchain
| Tool | Version | Note |
|---|---|---|
| JDK | 21 | Gradle runs on JDK 21. Newer JDKs can break AGP or Kotlin |
| Android SDK | platform `android-37`, build-tools current | compileSdk 37 is required by Compose BOM 2026.09 |
| Gradle | wrapper (9.8.x) | always use `gradlew`, never a global Gradle |
| uv | ≥ 0.9 | manages Python 3.12 for `studio/` and `tools/sample/` |

## Windows (local)
```powershell
$env:JAVA_HOME='C:\Program Files\Android\openjdk\jdk-21.0.8'   # adjust to your JDK 21
.\gradlew.bat --version
```
`local.properties` must escape the drive colon and backslashes: `sdk.dir=C\:\\Users\\<you>\\AppData\\Local\\Android\\Sdk`. Lint reports `PropertyEscape` otherwise. The file is gitignored.

Known Windows issue in `tools/sample` and `studio`: an old `onnxruntime.dll` on PATH shadows the installed wheel's runtime and can crash native TTS with an unavailable API version. Both load the absolute `onnxruntime/capi/onnxruntime.dll` path before importing Sherpa. Keep that preload when refactoring; Studio's runtime dependency is Windows-only so Linux ARM64 remains independent.

## Devcontainer / Codespaces (template)
```jsonc
{
  "name": "LearnOnTheRoad",
  "image": "mcr.microsoft.com/devcontainers/java:21",
  "features": {
    "ghcr.io/devcontainers/features/python:1": { "version": "3.12" },
    "ghcr.io/nordcominc/devcontainer-features/android-sdk:1": { "platform": "37", "build_tools": "36.0.0" }
  },
  "postCreateCommand": "pipx install uv && cd studio && uv sync && cd .. && ./gradlew --version",
  "hostRequirements": { "memory": "8gb", "cpus": 4 }
}
```
A devcontainer cannot run the Android Auto DHU or an emulator with Play services. Use it for builds, unit tests, lint and Studio, and do DHU testing on a local machine.

## Verify
```bash
./gradlew ktlintCheck testDebugUnitTest test assembleDebug
cd studio && uv run pytest
```
