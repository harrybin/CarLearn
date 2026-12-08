---
name: android-security-review
description: Review LearnOnTheRoad Android code (manifest, exported components, package import, network, storage, signing) for security issues. Use when changing AndroidManifest.xml, PackageImporter/ManifestParser, ArtworkProvider, the playback service, network config, or release signing.
---

# Android security review (LearnOnTheRoad)

Work through the checklist for the changed area and report concrete findings with file:line references. Each finding needs a severity rating and a fix.

## Exported components
- [ ] Every `android:exported="true"` is intentional. The expected set is `MainActivity` (launcher and media search), `LearnOnTheRoadPlaybackService` (media browser) and `ArtworkProvider` (read-only artwork).
- [ ] `ArtworkProvider` only serves files listed in an installed course manifest. It rejects `..`, absolute paths and unknown course ids and supports no write operations (`insert/update/delete` throw or return 0).
- [ ] Custom session commands (`BOOKMARK`, `REPEAT_PASSAGE`, `SLEEP_TIMER`) only affect playback state and validate their extras.

## Package import (untrusted input)
- [ ] Zip-Slip: entry names pass `ManifestParser.isSafePath` and the canonical path stays inside the staging directory.
- [ ] Zip-bomb limits are counted while inflating, not taken from header sizes.
- [ ] Every media file is listed in `files`, and its SHA-256 is verified before the course becomes visible.
- [ ] Texts contain no markup; URLs are https only; ids match the id pattern; time ranges are valid.
- [ ] Failure leaves no partial course behind (staging dir is deleted).
- [ ] A new validation rule comes with a negative test in `ManifestParserTest` or `PackageImporterTest`.

## Network & storage
- [ ] `network_security_config` keeps `cleartextTrafficPermitted="false"`.
- [ ] Studio connections pin the certificate fingerprint from the QR code. Tokens live in the Android Keystore only.
- [ ] `allowBackup=false` and the data extraction rules exclude all domains.
- [ ] No secrets, tokens, or full file paths in logs.

## Build & release
- [ ] Release builds use R8 (`isMinifyEnabled`, `isShrinkResources`). Keep rules are only added for reflection or serialization.
- [ ] Signing material comes from env vars or secrets only. No keystore files are committed.
- [ ] New dependencies are justified, pinned in `gradle/libs.versions.toml`, and covered by Dependabot.

Run `.\gradlew.bat lintDebug` and check the `ExportedService`/`ExportedContentProvider` warnings against this list.
