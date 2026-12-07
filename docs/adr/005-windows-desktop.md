# ADR 005 - CarLearn Studio as a Windows PC app

- Status: Accepted
- Date: 2026-12-07

## Context

Android is the offline player, the Hermes plugin the agent integration on the
Raspberry Pi. The CPU-intensive course generation needs a usable PC app:
a Pi test reached only 64 percent after 90 minutes. The existing Python pipeline
must remain reusable unchanged. React is a preferred UI stack.

## Decision

`desktop/` contains React/TypeScript in **pywebview with Windows WebView2**.
The bundled, trusted UI files talk to Python directly via the pywebview bridge.
No UI HTTP API, no additional backend service, no
.NET project and no Node runtime in the shipped app. WebView2 internally uses
pywebview's Windows interop; this is not a .NET application architecture.

A separate Python worker calls `carlearn_studio.pipeline.build_package`.
Progress arrives as JSON lines; cancellation uses a job-specific
`cancel.request` file and a cancellation event. No blocking stdin reader:
in the Windows test, it blocked loading native NumPy libraries.
The existing validated chapter drafts remain in the Studio cache. After a
restart, the same URL and language can be started again. A cancelled
job is never offered as a finished package.

An optional token is stored exclusively in the Windows Credential Manager.
The worker reads it itself and sets it only in its own process environment for the
Copilot SDK. Alternatively, the existing Copilot CLI sign-in is used.
The UI can neither query nor read back stored secrets.

Only after pairing is explicitly started does the app bind the existing authenticated
HTTPS API to a specific private IPv4 address. Certificate pinning, one-time
QR pairing and signed packages remain unchanged. A desktop adapter adds
an authenticated library list without changing the parallel Studio development.

## Alternatives

- Tauri + Python sidecar: additional Rust toolchain and two process/IPC systems,
  with no benefit for the Python pipeline, which already exists in full.
- Electron: an unnecessary second Chromium/Node runtime on Windows.
- Native Python widgets: less suited to the desired React UI.
- .NET: additional stack and Python interop instead of direct library use.

## Consequences

- PyInstaller one-directory build as a portable Windows ZIP, with Python and native
  libraries; WebView2 Runtime is a prerequisite. No admin rights required.
- The frontend build needs Node, the user does not. No CDN scripts, no remote UI,
  no HTML from courses. React escapes content; CSP blocks network and navigation.
- Verified Piper voices are downloaded on first generation, as in Studio.
  No cloud TTS. CLI and desktop share the implementation, but by default
  not the private data folders or signing keys.
- The worker may be terminated on forced close; unfinished jobs
  remain resumable, packages that were already fully generated are preserved.
