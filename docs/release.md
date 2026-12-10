# Release

## All products + Google Play testing + gated production

Use **release-all** (`.github/workflows/release-all.yml`) for a single GitHub
release with every product, a Play Store test release and an approval-gated Play
production release of the same build. It reuses `release-android`,
`release-studio`, `desktop-ci`, `hermes-plugin-ci` and the shared gated stage
`play-production.yml` via `workflow_call`; the standalone workflows remain available.

```mermaid
flowchart LR
  PF[preflight] --> A[android] & S[studio] & H[hermes]
  A --> D[desktop]
  A & S & D & H --> C[collect: all + public assets]
  C --> P[play: test track]
  P --> R[GitHub release, latest]
  R --> PR[production: approval in play-production]
```

| Input | Default | Meaning |
| --- | --- | --- |
| `bump` | `patch` | Next shared `vX.Y.Z` tag and Android versionCode; also supports `minor`/`major` |
| `track` | `internal` | Play test track: `internal`, `alpha` or `beta` |
| `play_status` | `completed` | `draft` when the Play app itself is still a draft; a draft is not yet installable by testers |
| `release_notes` | empty | Play "What's new", max 500 characters |
| `production` | `true` | After the test upload, queue the promotion of the **same versionCode** to Play `production`; it waits for approval |
| `build_only` | **`true`** | Builds/tests every product and collects artifacts, but creates **no tag, GitHub release or Play edit/upload** |

Only a manual dispatch on `main` with `build_only=false` publishes. Any other
trigger or ref is a dry run (the preflight job computes `publish=false`).
First run the safe build-only path:

```powershell
Remove-Item Env:\GH_TOKEN,Env:\GITHUB_TOKEN -ErrorAction SilentlyContinue
gh workflow run release-all -R harrybin/LearnOnTheRoad --ref main -f build_only=true
```

Only with explicit release approval, publish to internal testing and queue production:

```powershell
gh workflow run release-all -R harrybin/LearnOnTheRoad --ref main -f build_only=false -f track=internal -f play_status=completed
```

Add `-f production=false` to stop after the test track.

The Actions artifact `release-all-<version>` (90 days) keeps **every** product
under `all/`: signed Android AAB and APK, R8 mapping, public upload certificate,
Studio CLI Windows EXE, wheel/sdist, `learnontheroad_studio-constraints.txt`,
the desktop setup, ZIP and standalone EXE, the Hermes plugin archive and installer,
with their own `SHA256SUMS.txt`. The collector rejects missing, duplicate, empty
or unexpected files.

Only end-user downloads go into the GitHub release (`public/` in the artifact):

| Asset | For |
| --- | --- |
| `LearnOnTheRoad-<version>.apk` | Android phone (sideload; Play testers install from Google Play) |
| `LearnOnTheRoad-Studio-Setup-<version>-windows-x64.exe` | Windows PC app (Intel/AMD), per-user installer with in-place updates ([desktop.md](desktop.md)) |
| `LearnOnTheRoad-Studio-Setup-<version>-windows-arm64.exe` | Windows PC app, native Windows 11 on ARM, same installer/updates |
| `LearnOnTheRoadStudio-<version>-win-<x64/arm64>-full.nupkg`, `releases.win-<x64/arm64>.json` | Velopack update package and feed per architecture; installed Studio downloads them for in-app updates |
| `learnontheroad-hermes-plugin-<version>.tar.gz` | Hermes bundle: plugin `carlearn/`, Studio wheel, locked constraints and `install.sh` ([hermes.md](hermes.md#install-from-a-github-release)) |
| `SHA256SUMS.txt` | SHA-256 of exactly these files (the updater verifies the package against it) |

GitHub always adds the "Source code (zip/tar.gz)" links to a tagged release;
they cannot be removed.
The desktop job waits for Android and receives its resolved release version
through the reusable workflow's `release_version` input (`RELEASE_VERSION` in
the build). It does not independently calculate a version from changing tags.
The portable ZIP stays in Actions artifacts; it cannot substitute for a missing setup EXE.
All component builds and their tests must succeed before Play is touched.
The Android reusable workflow reserves the shared version tag under the
existing `release-version` lock on publishing runs, but performs no deployment.
Aggregate runs are serialized. Play upload then uses the `play-internal`
environment, the same `PLAY_*` secrets and applicationId `harrybin.carlearn`.
Missing service-account credentials fail instead of silently skipping Play.
Only after the test upload succeeds is the single GitHub release created. It is
**not** a pre-release and is marked **latest**, so
`https://github.com/harrybin/LearnOnTheRoad/releases/latest/download/<asset>`
serves the Windows setups, Velopack feeds/packages, the Hermes bundle and the checksums (see [hermes.md](hermes.md#install-from-a-github-release)).
Its deployments table shows the Play test status and the pending production stage.

**Production gate:** the `production` job calls `play-production.yml`, the same
stage `release-android` uses. It runs in the GitHub environment
`play-production` (required reviewer: harrybin; no branch restriction), so the
run pauses until a reviewer approves it under **Review deployments**. Rejecting
leaves the build on the test track. After approval it promotes the tested
versionCode (no new upload) and updates the release's production row. The Play
service account needs **Release to production** for this step.

**Current upload-key prerequisite:** the newly configured upload key must be
accepted through an **upload-key reset in Play Console** before uploads signed
with it will work. A wrong-key rejection stops publication with this diagnostic;
do not replace the app, change signing identities or bypass verification.

For a failed build or rejected Play upload, the tag may already be reserved,
but the aggregate artifact remains downloadable once collection succeeds.
Correct the underlying problem, then use **Re-run failed jobs** on that same
run to retain its version and built artifacts. If only GitHub release creation
failed, retry that job, not the successful Play upload. A fresh dispatch reserves
a new version. Do not blindly rerun a Play job if its commit outcome is uncertain:
inspect the selected track/versionCode in Console first. An accepted native
build cannot be replaced at the same Play versionCode; distribute a corrected
build with a new version. Existing test-track releases can be halted in Console.

Standalone `release-android` and `release-studio` releases do not contain the
Hermes bundle. If one of them becomes the GitHub "latest" release, the Hermes
one-liner fails at the checksum lookup; then use the pinned command of a
release-all release.

## Android app → Google Play (internal testing)

`release-android.yml` remains the standalone Android release workflow, modelled on alfatherapp's `release.yml`. It runs via **workflow_dispatch** or as the reusable Android build for `release-all`; tags are created by the workflow itself.

```mermaid
flowchart LR
  V[version: next vX.Y.Z + versionCode, reserve tag] --> B[build: signed AAB/APK, mapping, SHA256SUMS]
  B --> T[test: ktlint, Lint, tests, Kover]
  B --> D[deploy-test: Play test track + GitHub pre-release]
  T --> P[deploy-production: approval in play-production, promote same versionCode]
  D --> P
```

| Input | Default | Meaning |
|---|---|---|
| `bump` | `patch` | Version part to increase over the highest `vX.Y.Z[-suffix]` tag (`v0.1.0-beta.2` counts as 0.1.0, so the first automated release is 0.1.1) |
| `track` | `internal` | Play test track for the upload: `internal`, `alpha` (closed testing) or `beta` (open testing) |
| `play_status` | `completed` | `completed` rolls out; `draft` only creates the release (required while the Play app itself is still a draft) |
| `test_only` | `false` | Publish to internal testing only; also allowed from feature branches. Without it the workflow only runs on `main` |
| `release_notes` | empty | "What's new" (max 500 characters) for the languages in repo variable `PLAY_NOTES_LANGUAGES` (default `de-DE,en-US`; each must be a store-listing language) |
| `build_only` | `false` | Build and test only: no tag, no Play upload, no GitHub release. For validating the pipeline |

```powershell
Remove-Item Env:\GH_TOKEN,Env:\GITHUB_TOKEN -ErrorAction SilentlyContinue
gh workflow run release-android -R harrybin/LearnOnTheRoad --ref main -f test_only=true -f play_status=draft -f release_notes="Neue Visuals und Fehlerbehebungen"
```

- **Version:** `tools/release/next_version.py` computes versionName `X.Y.Z` and versionCode `X*1000000 + Y*10000 + Z*100` (0.1.1 → 10100, always above the first manual upload's 5). The version job pushes the tag `vX.Y.Z` first, so overlapping runs never share a version. Gradle reads `LEARNONTHEROAD_VERSION_NAME`/`LEARNONTHEROAD_VERSION_CODE`, with legacy `CARLEARN_*` fallback (locally: `0.1.0-dev`/1).
- **Build:** refuses to run without all four `PLAY_UPLOAD_*` secrets (no debug-signed releases), builds the R8 bundle and release APK, deletes the keystore in an `if: always()` step and stores `LearnOnTheRoad-<v>.aab`, `.apk`, `-mapping.txt`, `-upload-certificate.pem` and `SHA256SUMS.txt` as artifact `release-<v>` (90 days). The run summary shows the AAB signer fingerprint. Package `harrybin.carlearn`, its debug suffix, signing keys and existing secret names remain unchanged ([ADR 006](adr/006-learnontheroad-rename.md)).
- **Test** runs in parallel with **deploy-test**; production needs both.
- **deploy-test** (environment `play-internal`): `tools/release/play_publish.py upload` sends AAB and mapping via the Play Developer API to the selected test track (default `internal`) with release name, notes and status, checks the versionCode and creates the GitHub pre-release `vX.Y.Z` with a deployments table. **If `PLAY_SERVICE_ACCOUNT_JSON` is missing, the run still succeeds:** deploy-test skips the upload with a notice in the run summary, the pre-release carries the signed AAB for a manual upload, and deploy-production is skipped.
- **deploy-production** (shared `play-production.yml`; only `main`, not `test_only`, and only after a successful Play upload): waits for approval in environment `play-production` (required reviewer: harrybin), promotes the same versionCode to `production` and marks the GitHub release as released.
- Script tests: `python -m unittest discover -s tools/release/tests` (also run in the version job).
- R8 note: ML Kit discovers its component registrars by reflection; `app/proguard-rules.pro` keeps their constructors (otherwise the QR scanner fails in release builds).

```powershell
gh run download <run-id> -R harrybin/LearnOnTheRoad -n release-0.1.1 -D .\play-build
```
### Secrets (repository; also apply in the `play-internal`/`play-production` environments)

| Secret | Content | Status |
|---|---|---|
| `PLAY_UPLOAD_KEYSTORE` | Upload keystore **PKCS12** (`upload-key-portable.p12`) as Base64 | set (06.12.2026) |
| `PLAY_UPLOAD_KEYSTORE_PASSWORD` | Keystore password | set |
| `PLAY_UPLOAD_KEY_ALIAS` | Alias of the key in the keystore | set |
| `PLAY_UPLOAD_KEY_PASSWORD` | Key password (for PKCS12 usually = keystore password) | set |
| `PLAY_SERVICE_ACCOUNT_JSON` | JSON key of the service account `play-publisher` | existing credential; listing-management permission is currently missing; without a key the release workflow skips upload |

The workflow decodes the keystore to `$RUNNER_TEMP/upload.p12`. Beforehand, it uses `keytool -storetype PKCS12` to check that password and alias match. The Gradle `signingConfig` sets `storeType = pkcs12`; this can be overridden with `LEARNONTHEROAD_KEYSTORE_TYPE=jks` (legacy `CARLEARN_KEYSTORE_TYPE` fallback). The file is deleted after the build. **Keystores (`*.p12`, `*.jks`, …) never belong in the repo**; `.gitignore` excludes them.

Set secrets without values ending up in history or logs:

```powershell
Remove-Item Env:\GH_TOKEN,Env:\GITHUB_TOKEN -ErrorAction SilentlyContinue
# Keystore (adjust path)
[Convert]::ToBase64String([IO.File]::ReadAllBytes('C:\Pfad\zu\upload-key-portable.p12')) | gh secret set PLAY_UPLOAD_KEYSTORE -R harrybin/LearnOnTheRoad
# Read alias (prompts for the keystore password)
& 'C:\Program Files\Android\openjdk\jdk-21.0.8\bin\keytool.exe' -list -storetype PKCS12 -keystore 'C:\Pfad\zu\upload-key-portable.p12'
# Passwords and alias interactively
foreach ($name in 'PLAY_UPLOAD_KEYSTORE_PASSWORD','PLAY_UPLOAD_KEY_PASSWORD','PLAY_UPLOAD_KEY_ALIAS') {
    $v = Read-Host -AsSecureString $name
    [Net.NetworkCredential]::new('', $v).Password | gh secret set $name -R harrybin/LearnOnTheRoad
}
gh secret list -R harrybin/LearnOnTheRoad
```

Locally, Gradle signs if `LEARNONTHEROAD_KEYSTORE_PATH`, `LEARNONTHEROAD_KEYSTORE_PASSWORD`, `LEARNONTHEROAD_KEY_ALIAS` and `LEARNONTHEROAD_KEY_PASSWORD` are set (optionally `LEARNONTHEROAD_KEYSTORE_TYPE`, default `pkcs12`). Existing `CARLEARN_*` counterparts remain fallback names. Without them, an unsigned release build is produced. Repository secrets remain `PLAY_UPLOAD_*`.

### Service account (`PLAY_SERVICE_ACCOUNT_JSON`)

The service account already exists from Alfather: Google Cloud project `rising-field-516422-s3`, account `play-publisher`. For LearnOnTheRoad:

1. **Set the key as a secret.** There are two ways:
   - *New key (recommended):* Google Cloud Console → IAM → Service Accounts → `play-publisher` → Keys → "Add key" → JSON. Then immediately set the file and delete it:

     ```powershell
     Get-Content -Raw 'C:\Pfad\zu\play-publisher.json' | gh secret set PLAY_SERVICE_ACCOUNT_JSON -R harrybin/LearnOnTheRoad
     Remove-Item 'C:\Pfad\zu\play-publisher.json'
     ```

   - *Reuse an existing key:* if the JSON file is still available locally, use the same command. A secret cannot be read out of the alfather repo.
2. **Grant the service account access to LearnOnTheRoad:** Play Console → **Users and permissions** → `play-publisher@rising-field-516422-s3.iam.gserviceaccount.com` (if missing: **Invite new users** with this e-mail) → **App permissions** → select the existing app (`harrybin.carlearn`) → permissions **View app information**, **Release apps to testing tracks** (plus **Release to production** if the `production` track will be used) → **Apply** → **Save changes**. Listing-only updates separately need **Manage store presence**; release rights alone are insufficient. The Google Cloud project needs the *Google Play Android Developer API* enabled (already the case for Alfather). Changes can take a few minutes to apply.
3. **Upload the first AAB manually.** The Play Developer API cannot create apps and only uploads once at least one release exists. So first build an AAB (`-f build_only=true`) and upload it manually in Play Console → Test → Internal testing. For `harrybin.carlearn` this is versionCode 5 (`CarLearn-harrybin.carlearn-0.1.0-beta.3.aab`). After that, `release-android` publishes automatically.

### One-time setup in the Play Console

1. Use the existing app with package `harrybin.carlearn` in the same developer account as Alfather. Do not create a replacement app or change the applicationId. The Kotlin namespace `de.harrybin.learnontheroad` is independent of the Play identity.
2. Enable **Play App Signing** and register `upload-key-portable.p12` as the upload key. The certificate is generated by `keytool -exportcert -rfc -storetype PKCS12 -keystore upload-key-portable.p12 -alias <alias>`.
3. Upload the first AAB **manually** (see above). The Play API only allows uploads after that.
4. Internal testing: tester list (≤ 100 e-mails) and opt-in link.
5. Store listing de/en ([texts](store-listing.md)) with `docs/design/play-icon-512.png` and `docs/design/feature-graphic-1024x500.png`, plus screenshots from the phone (`docs/images/`) and Android Auto.
6. Data safety: no data collection, no tracking (see [privacy.md](privacy.md)). Intended privacy URL after Pages deployment: `https://harrybin.github.io/LearnOnTheRoad/privacy`; verify it resolves before changing the Console link.
7. Content rating, target audience.
8. Android Auto: in a real car, Android Auto only lists media apps installed by Google Play (sideloaded APKs need the Android Auto developer setting "Unknown sources", which head units may still ignore). An internal-testing install from Play is therefore the way to test in the car. If the app does not appear, add the Android Auto form factor under Test and release → Advanced settings → Form factors. For closed testing and production, the app must pass the Android Auto quality review ([android-auto.md](android-auto.md)).
9. Switching the phone from a debug or GitHub APK to the Play build requires uninstalling the old app first (different signature), which deletes its local courses and progress. Export the courses beforehand if needed.
10. App content -> Permissions for foreground services: declare `MEDIA_PLAYBACK` for user-started audiobook playback and `DATA_SYNC` for Studio course transfers. Use the [public demonstration videos and English justifications](play/README.md); for the offered German choices, the network flow fits **Verarbeitung im Netzwerk -> Sonstiger** (or **Upload or download** if available), not backup/restore or transcoding. After merging the evidence PR, verify both video links while signed out before submitting the declaration. No release or Play upload is needed to publish this evidence.

## Listing-only metadata update after merge

**Preparation only; no live update is authorized now.** The Play Console is not
signed in and the existing service account lacks listing-management rights.
Neither merge nor the release workflows automatically update store text.

The authoritative files are [`play-listings/de-DE.json`](play-listings/de-DE.json)
and [`play-listings/en-US.json`](play-listings/en-US.json). Both titles are exactly
`LearnOnTheRoad`. Review the phone-first descriptions before proceeding.

1. After merge, check out the reviewed `main` commit. Obtain explicit owner
   authorization for this live metadata change and have the owner grant the
   existing account **Manage store presence** for `harrybin.carlearn`. Do not
   create/rotate credentials or broaden permissions automatically. Existing
   `de-DE` and `en-US` locales must already exist in the Console.
2. Save the current titles/descriptions as a private rollback copy in the same
   three-field JSON format. Coordinate with Console editors; do not make
   concurrent edits while applying.
3. Validate offline (no credential, API or dependency installation needed):

   ```powershell
   python -m unittest discover -s tools/release/tests
   python tools/release/play_listings.py
   ```

4. Only when authorized after merge, run from a trusted environment with the
   existing `PLAY_SERVICE_ACCOUNT_JSON` injected as an environment secret. GitHub
   secrets cannot be read back; do not print the JSON or place it in arguments.
   The same secret may be injected by a separately reviewed manual workflow;
   this repository intentionally provides no automatic live listing workflow.

   ```powershell
   python -m pip install -r tools/release/requirements-play.txt
   python tools/release/play_listings.py --apply --confirm-package harrybin.carlearn
   ```

The default is an entirely offline dry-run. Apply uses a **fresh Play edit**,
`edits.listings.list/update`, `edits.validate` and `edits.commit`, with the package
hard-coded to `harrybin.carlearn`. Only the title, short description and full
description of those two existing locales are changed. An existing listing
video is preserved. Tracks, binaries, screenshots, icons, release notes and
other app details are not modified. Matching text is a no-op; failed uncommitted
edits are deleted. Permission errors stop the script without automatic retry.

Verify both locales in Console and the public listing after Play review and
propagation. Stop and investigate any unexpected difference. Rollback is the
same reviewed/authorized command with `--listings-dir` pointing to the saved
prior JSON files, including their prior titles. Never publish an AAB or promote
a track just to change text.
Offline regression checks run in `release-tools-ci.yml` without any Play secrets.

## LearnOnTheRoad Studio

A tag `studio-v0.2.0` triggers `release-studio.yml`. The workflow builds a wheel and sdist as well as a Windows EXE with PyInstaller and attaches everything to a GitHub release.

### Windows EXE signing (CLI and desktop)

Authenticode signing is optional until a real certificate is configured. It applies
to `studio\dist\learnontheroad_studio.exe` in `release-studio.yml` (Studio tags and manual
runs on `main`) and to `LearnOnTheRoad-Studio.exe` **before** the desktop ZIP is built in
`desktop-ci.yml` (push/manual runs on `main`, including `release-all.yml`, which passes its
secrets on). When signing is configured, `vpk pack --signTemplate` calls the same helper (one
file at a time) for Velopack's `Update.exe`, the setup `LearnOnTheRoad-Studio-Setup-<version>-windows-<arch>.exe`
(x64 and arm64 matrix jobs) and remaining executables; the already signed app EXE and DLL/PYD files are excluded.
`build.ps1` then gates the release: `tools\windows\assert-signed.ps1` requires a valid, timestamped signature from one
signer on the program EXE and setup, and `test-install.ps1 -RequireSignature` checks the installed EXE and
`Update.exe`. The updater only accepts packages from the same signer once the installed EXE is signed.
`desktop\test-velopack-signing.ps1` proves this wiring in every CI run with a stub signer. PRs and other branches remain unsigned
and receive no signing credentials. No certificate is generated by the workflows.
As of v0.1.4 no `WINDOWS_SIGNING_*` secret is configured, so released EXEs and setups are unsigned.

Configure these repository secrets/variables in GitHub Settings -> Secrets and
variables -> Actions:

| Kind | Name | Value |
|---|---|---|
| Secret | `WINDOWS_SIGNING_PFX_BASE64` | Base64-encoded password-protected PFX/PKCS12 containing one Code Signing certificate and its private key (chain certificates are allowed) |
| Secret | `WINDOWS_SIGNING_PFX_PASSWORD` | PFX password, non-empty |
| Variable | `WINDOWS_SIGNING_REQUIRED` | Optional: `true` makes trusted builds fail if the secrets are absent |
| Variable | `WINDOWS_SIGNING_TIMESTAMP_URL` | Optional RFC 3161 endpoint; default `http://timestamp.digicert.com` |

Use a Windows-trusted public CA Code Signing certificate. Modern CA policies often
require hardware-backed or remote keys: use this PFX route only if the CA permits
an exportable key. Hardware-token/cloud-only certificates require a separate
provider integration; no signing service or account is provisioned here.
The timestamp endpoint is used only during CI signing, not by the shipped app.
HTTP is customary for RFC 3161 because the timestamp response is cryptographically
signed; HTTPS endpoints can also be configured.

Upload the PFX and password using the GitHub secrets UI; never commit them or print
their values in workflow logs. `*.pfx` and `*.p12` are already ignored. Restrict
repository write access, protect `main` and restrict creation of `studio-v*` tags:
these refs can execute code with signing credentials. Use only disposable,
GitHub-hosted Windows runners, not shared/self-hosted machines.

The shared `tools\windows\sign-executable.ps1` helper decodes the PFX into a unique,
current-user-only directory under `RUNNER_TEMP`, imports the key without making it
exportable, signs with SHA-256 and an RFC 3161 SHA-256 timestamp, then verifies the
signature, expected signer and timestamp. The PFX password is never a command-line
argument. A `finally` block removes newly imported certificates/private keys and
the temporary directory, including on failure. Pre-existing certificates are
preserved; an already installed leaf signer causes a failure. Runner disposal is
the final cleanup boundary if the job is forcibly terminated.

With neither secret set, builds explicitly report that the EXE is unsigned and
continue as before. Partial configuration, an invalid/expired/untrusted certificate,
timestamp failure or failed verification stops publication; there is no unsigned
fallback. To enforce signed distribution after setup, set `WINDOWS_SIGNING_REQUIRED`
to `true`. To deliberately return to unsigned builds, remove both secrets and that
variable. Previously published artifacts are not retroactively signed.

A trusted signature identifies the publisher and protects integrity; it does
**not** guarantee the disappearance of SmartScreen warnings. Reputation, CA trust
and organizational policies still apply. Do not instruct users to bypass warnings.
The ZIP itself and third-party bundled DLLs are not re-signed.

Signing regression tests use Pester mocks, not real certificates or timestamp
requests, and run in both Windows CI paths. They can also be run from the repo root:

```powershell
powershell.exe -NoProfile -File .\tools\windows\test-sign-executable.ps1
```
