# Release

## Android app → Google Play (internal testing)

`release-android.yml` is the only Android release workflow (modelled on AllFather's `release.yml`). Two triggers:

- **Tag** `git tag v0.1.0 && git push origin v0.1.0`: track `internal`, status `completed`, plus a GitHub release with APK and AAB.
- **Manual run** (`workflow_dispatch`) with these inputs:

  | Input | Default | Meaning |
  |---|---|---|
  | `version_name` | `0.1.0-run<N>` | versionName |
  | `track` | `internal` | `internal`, `alpha`, `beta` or `production` |
  | `status` | `completed` | `completed` rolls out; `draft` only uploads (needed while the Play app itself is still a draft) |
  | `release_notes` | `CarLearn <version>` | "What's new" for de-DE and en-US, max 500 characters |
  | `publish` | `true` | `false` builds without uploading |

  ```powershell
  gh workflow run release-android -R harrybin/CarLearn --ref main -f version_name=0.1.0-beta.4 -f release_notes="Neue Visuals und Fehlerbehebungen"
  ```

- `versionCode` is `GITHUB_RUN_NUMBER`, so it rises with every run (the first manual Play upload was versionCode 5). Re-running a failed run reuses its number; start a new run instead after a successful upload. Locally: 1 / `0.1.0-dev`.
- Without `PLAY_SERVICE_ACCOUNT_JSON`, the upload step is skipped with a notice and the run stays green; the AAB is then only in the run artifact.
- Every run stores the AAB, the APK, `mapping.txt` and the public upload certificate `upload_certificate.pem` as the run artifact `carlearn-release` (30 days). The run summary shows its SHA-256 fingerprint for Play App Signing:

  ```powershell
  gh workflow run release-android -R harrybin/CarLearn --ref main -f version_name=0.1.0-beta.3
  gh run download <run-id> -R harrybin/CarLearn -n carlearn-release -D .\play-build
  ```
- R8 note: ML Kit discovers its component registrars by reflection; `app/proguard-rules.pro` keeps their constructors (otherwise the QR scanner fails in release builds).
- The workflow verifies (ktlint, Lint, tests, Kover) and then builds the signed **AAB** and **APK** with R8 and resource shrinking.
- Upload to the selected Play track with release notes, but only if `PLAY_SERVICE_ACCOUNT_JSON` is set. For tags, a GitHub release with APK, AAB and automatic release notes follows.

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
2. **Grant the service account access to CarLearn:** Play Console → **Users and permissions** → `play-publisher@rising-field-516422-s3.iam.gserviceaccount.com` (if missing: **Invite new users** with this e-mail) → **App permissions** → **Add app** → CarLearn (`harrybin.carlearn`) → permissions **View app information**, **Release apps to testing tracks** (plus **Release to production** if the `production` track will be used) → **Apply** → **Save changes**. The Google Cloud project needs the *Google Play Android Developer API* enabled (already the case for Alfather). Changes can take a few minutes to apply.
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
