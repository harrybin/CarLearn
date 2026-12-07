# Release

## Android app → Google Play (internal testing)

A release starts with a tag: `git tag v0.1.0 && git push origin v0.1.0` triggers `release-android.yml`.

- `versionName` comes from the tag (without `v`) or, for a manual run, from the input `version_name` (env `CARLEARN_VERSION_NAME`). `versionCode` comes from `GITHUB_RUN_NUMBER` (locally: 1 / `0.1.0-dev`).
- Every run stores the AAB, the APK, `mapping.txt` and the public upload certificate `upload_certificate.pem` as the run artifact `carlearn-release` (30 days). The run summary shows its SHA-256 fingerprint for Play App Signing:

  ```powershell
  gh workflow run release-android -R harrybin/CarLearn --ref main -f version_name=0.1.0-beta.3
  gh run download <run-id> -R harrybin/CarLearn -n carlearn-release -D .\play-build
  ```
- R8 note: ML Kit discovers its component registrars by reflection; `app/proguard-rules.pro` keeps their constructors (otherwise the QR scanner fails in release builds).
- The workflow verifies (ktlint, Lint, tests, Kover) and then builds the signed **AAB** and **APK** with R8 and resource shrinking.
- Upload to the Play track **internal**, but only if `PLAY_SERVICE_ACCOUNT_JSON` is set. After that comes a GitHub release with APK and AAB and automatic release notes.

### Secrets (repository; also apply in the `play-internal` environment)

| Secret | Content | Status |
|---|---|---|
| `PLAY_UPLOAD_KEYSTORE` | Upload keystore **PKCS12** (`upload-key-portable.p12`) as Base64 | set (06.12.2026) |
| `PLAY_UPLOAD_KEYSTORE_PASSWORD` | Keystore password | open (set by the user) |
| `PLAY_UPLOAD_KEY_ALIAS` | Alias of the key in the keystore | open (set by the user) |
| `PLAY_UPLOAD_KEY_PASSWORD` | Key password (for PKCS12 usually = keystore password) | open (set by the user) |
| `PLAY_SERVICE_ACCOUNT_JSON` | JSON key of the service account `play-publisher` | open, optional for the first run (see below) |

The workflow decodes the keystore to `$RUNNER_TEMP/upload.p12`. Beforehand, it uses `keytool -storetype PKCS12` to check that password and alias match. The Gradle `signingConfig` sets `storeType = pkcs12`; this can be overridden with `CARLEARN_KEYSTORE_TYPE=jks`. The file is deleted after the build. **Keystores (`*.p12`, `*.jks`, …) never belong in the repo**; `.gitignore` excludes them.

Set secrets without values ending up in history or logs:

```powershell
Remove-Item Env:\GH_TOKEN,Env:\GITHUB_TOKEN -ErrorAction SilentlyContinue
# Keystore (adjust path)
[Convert]::ToBase64String([IO.File]::ReadAllBytes('C:\Pfad\zu\upload-key-portable.p12')) | gh secret set PLAY_UPLOAD_KEYSTORE -R harrybin/CarLearn
# Read alias (prompts for the keystore password)
& 'C:\Program Files\Android\openjdk\jdk-21.0.8\bin\keytool.exe' -list -storetype PKCS12 -keystore 'C:\Pfad\zu\upload-key-portable.p12'
# Passwords and alias interactively
foreach ($name in 'PLAY_UPLOAD_KEYSTORE_PASSWORD','PLAY_UPLOAD_KEY_PASSWORD','PLAY_UPLOAD_KEY_ALIAS') {
    $v = Read-Host -AsSecureString $name
    [Net.NetworkCredential]::new('', $v).Password | gh secret set $name -R harrybin/CarLearn
}
gh secret list -R harrybin/CarLearn
```

Locally, Gradle signs if the environment variables `CARLEARN_KEYSTORE_PATH`, `CARLEARN_KEYSTORE_PASSWORD`, `CARLEARN_KEY_ALIAS` and `CARLEARN_KEY_PASSWORD` are set (optionally `CARLEARN_KEYSTORE_TYPE`, default `pkcs12`). Without them, an unsigned release APK is produced.

### Service account (`PLAY_SERVICE_ACCOUNT_JSON`)

The service account already exists from Alfather: Google Cloud project `rising-field-516422-s3`, account `play-publisher`. For CarLearn:

1. **Set the key as a secret.** There are two ways:
   - *New key (recommended):* Google Cloud Console → IAM → Service Accounts → `play-publisher` → Keys → "Add key" → JSON. Then immediately set the file and delete it:

     ```powershell
     Get-Content -Raw 'C:\Pfad\zu\play-publisher.json' | gh secret set PLAY_SERVICE_ACCOUNT_JSON -R harrybin/CarLearn
     Remove-Item 'C:\Pfad\zu\play-publisher.json'
     ```

   - *Reuse an existing key:* if the JSON file is still available locally, use the same command. A secret cannot be read out of the alfather repo.
2. **Grant the service account access to CarLearn:** Play Console → Users and permissions → `play-publisher@rising-field-516422-s3.iam.gserviceaccount.com` → App permissions → **Add CarLearn**. Permissions: manage releases in testing tracks, view app information.
3. **Upload the first AAB manually.** The Play Developer API cannot create apps and only uploads once at least one release exists. So first run `release-android` via `workflow_dispatch` (without `PLAY_SERVICE_ACCOUNT_JSON` the upload is skipped). Then manually upload `app-release.aab` from the build artifacts or the GitHub release in Play Console → Test → Internal testing. From the next tag on, the workflow takes over.

### One-time setup in the Play Console

1. Create the app "CarLearn" (package `harrybin.carlearn`, same developer account as Alfather). The earlier draft with `de.harrybin.carlearn` cannot be renamed (Play does not allow package changes); delete it and create a new app.
2. Enable **Play App Signing** and register `upload-key-portable.p12` as the upload key. The certificate is generated by `keytool -exportcert -rfc -storetype PKCS12 -keystore upload-key-portable.p12 -alias <alias>`.
3. Upload the first AAB **manually** (see above). The Play API only allows uploads after that.
4. Internal testing: tester list (≤ 100 e-mails) and opt-in link.
5. Store listing de/en with `docs/design/play-icon-512.png` and `docs/design/feature-graphic-1024x500.png`, plus screenshots from the phone and Android Auto.
6. Data safety: no data collection, no tracking (see [privacy.md](privacy.md)). Privacy URL via GitHub Pages: `https://harrybin.github.io/CarLearn/privacy`.
7. Content rating, target audience.
8. Android Auto: in a real car, Android Auto only lists media apps installed by Google Play (sideloaded APKs need the Android Auto developer setting "Unknown sources", which head units may still ignore). An internal-testing install from Play is therefore the way to test in the car. If the app does not appear, add the Android Auto form factor under Test and release → Advanced settings → Form factors. For closed testing and production, the app must pass the Android Auto quality review ([android-auto.md](android-auto.md)).
9. Switching the phone from a debug or GitHub APK to the Play build requires uninstalling the old app first (different signature), which deletes its local courses and progress. Export the courses beforehand if needed.

## CarLearn Studio

A tag `studio-v0.2.0` triggers `release-studio.yml`. The workflow builds a wheel and sdist as well as a Windows EXE with PyInstaller and attaches everything to a GitHub release.

### Windows EXE signing (CLI and desktop)

Authenticode signing is optional until a real certificate is configured. It applies
to `studio\dist\carlearn-studio.exe` in `release-studio.yml` (Studio tags and manual
runs on `main`) and to `CarLearn-Studio.exe` **before** the desktop ZIP is built in
`desktop-ci.yml` (push/manual runs on `main`). PRs and other branches remain unsigned
and receive no signing credentials. No certificate is generated by the workflows.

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
