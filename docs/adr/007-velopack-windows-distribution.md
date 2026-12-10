# ADR 007: Velopack for Windows installation and updates

- Status: Accepted
- Date: 2026-12-09

## Context

Studio for Windows (x64 and native ARM64) was installed with Inno Setup and
updated by a custom helper that staged program files, ran the setup silently,
journaled backups and rolled back on failure. That helper was a large amount of
security-sensitive code, the Inno installer stub was 32-bit x86 (emulated on
ARM64), and the user decided to switch to [Velopack](https://velopack.io/).

## Decision

- Package with `vpk pack` 1.2.161 (pinned, matching the `velopack` Python
  package in `desktop/uv.lock`): pack ID `LearnOnTheRoadStudio`, channels
  `win-x64` and `win-arm64`, full packages only (no deltas, no portable ZIP from
  vpk). Setup prerequisites: WebView2 plus .NET Framework 4.6.2 (x64) or 4.8.1
  (ARM64). Velopack's Setup and `Update.exe` are native per architecture.
- Public release assets per architecture: the versioned setup
  `LearnOnTheRoad-Studio-Setup-<version>-windows-<arch>.exe`, the full package
  `LearnOnTheRoadStudio-<version>-win-<arch>-full.nupkg` and the feed
  `releases.win-<arch>.json`, all listed in `SHA256SUMS.txt`.
- Studio updates from `releases/latest/download` with Velopack's
  `UpdateManager`, keeps the explicit confirmation and active-job block, and
  additionally verifies the package against the feed, `SHA256SUMS.txt` and,
  once installs are signed, the same Authenticode publisher. `Update.exe`
  applies the update after Studio exits and restarts it.
- Signing reuses `tools/windows/sign-executable.ps1` through `--signTemplate`.
- Installations from v0.1.6 or older (Inno) migrate by running the new setup once;
  Studio then silently uninstalls the Inno copy. User data remains in
  `%LOCALAPPDATA%\CarLearnStudio`.

## Consequences

- The program directory moves to `%LOCALAPPDATA%\LearnOnTheRoadStudio`.
- The custom staging, journal and rollback code is removed; Velopack replaces
  `current\` and keeps the previous version running if an update fails.
- A manually re-run setup stops a running Studio, even during production;
  the documentation tells users to close Studio first.
- Velopack hooks start the app EXE briefly with `--veloapp-*` arguments during
  install, update and uninstall; the PyInstaller splash may flash then.
