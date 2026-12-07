---
name: play-release-setup
description: Set up or repair Google Play release signing and publishing for CarLearn (PKCS12 upload key, GitHub secrets, play-publisher service account, first manual AAB upload). Use when release-android fails at signing or Play upload, when rotating the upload key, or when onboarding the app to Play Console.
---

# Play release setup (CarLearn)

Package (applicationId) `harrybin.carlearn`; the Kotlin namespace stays `de.harrybin.carlearn`. Workflow `.github/workflows/release-android.yml` (tag `v*` or `workflow_dispatch`). Human-facing docs: `docs/release.md`.

## Hard rules
- The upload keystore (`upload-key-portable.p12`) **never** enters the repo or a worktree. Keep it outside, `.gitignore` covers `*.p12`, `*.pfx`, `*.jks`, `*.keystore`.
- Never print, echo or log secret values. Pipe them straight into `gh secret set`; do not pass them as arguments (`--body`), because arguments show up in the process list and shell history.
- Passwords and the alias are set by the user. If they are not known, hand the user the interactive commands below and don't ask for the values in chat.
- Clear tokens before running `gh` so the user's keyring login is used: `Remove-Item Env:\GH_TOKEN,Env:\GITHUB_TOKEN -ErrorAction SilentlyContinue`.

## Secrets (repository `harrybin/CarLearn`)
| Secret | Value |
|---|---|
| `PLAY_UPLOAD_KEYSTORE` | Base64 of the PKCS12 file |
| `PLAY_UPLOAD_KEYSTORE_PASSWORD` | store password |
| `PLAY_UPLOAD_KEY_ALIAS` | alias (`keytool -list -storetype PKCS12 -keystore <p12>`) |
| `PLAY_UPLOAD_KEY_PASSWORD` | key password (for PKCS12 usually the same as the store password) |
| `PLAY_SERVICE_ACCOUNT_JSON` | JSON key of `play-publisher@rising-field-516422-s3.iam.gserviceaccount.com` (shared with alfather) |

```powershell
Remove-Item Env:\GH_TOKEN,Env:\GITHUB_TOKEN -ErrorAction SilentlyContinue
[Convert]::ToBase64String([IO.File]::ReadAllBytes('C:\path\upload-key-portable.p12')) | gh secret set PLAY_UPLOAD_KEYSTORE -R harrybin/CarLearn
foreach ($name in 'PLAY_UPLOAD_KEYSTORE_PASSWORD','PLAY_UPLOAD_KEY_PASSWORD','PLAY_UPLOAD_KEY_ALIAS') {
    $v = Read-Host -AsSecureString $name
    [Net.NetworkCredential]::new('', $v).Password | gh secret set $name -R harrybin/CarLearn
}
Get-Content -Raw 'C:\path\play-publisher.json' | gh secret set PLAY_SERVICE_ACCOUNT_JSON -R harrybin/CarLearn
gh secret list -R harrybin/CarLearn
```

`keytool` comes with JDK 21: `C:\Program Files\Android\openjdk\jdk-21.0.8\bin\keytool.exe`.

## How signing works
1. The workflow decodes the secret to `$RUNNER_TEMP/upload.p12` (umask 077).
2. It runs `keytool -list -storetype PKCS12 -storepass:env … -alias …`, which catches a wrong password or alias before Gradle runs.
3. It exports `CARLEARN_KEYSTORE_PATH` and `CARLEARN_KEYSTORE_TYPE=pkcs12`. `app/build.gradle.kts` reads `CARLEARN_KEYSTORE_PASSWORD`, `CARLEARN_KEY_ALIAS` and `CARLEARN_KEY_PASSWORD`, and sets `storeType` explicitly.
4. The keystore is removed in an `if: always()` step.

## Play Console onboarding (once)
1. Create the app "CarLearn" (`harrybin.carlearn`) in the same developer account as alfather. **The API cannot create apps.**
2. Enable Play App Signing and register the upload certificate (`keytool -exportcert -rfc -storetype PKCS12 -keystore <p12> -alias <alias>`).
3. Users and permissions → `play-publisher@rising-field-516422-s3.iam.gserviceaccount.com` (invite it if missing) → App permissions → Add app CarLearn → View app information + Release apps to testing tracks (+ Release to production for the `production` track) → Apply → Save.
4. Run `release-android` once without `PLAY_SERVICE_ACCOUNT_JSON` (the upload step is then skipped), then **upload the first AAB manually** to Internal testing.
5. From then on, tags `v*` publish to the `internal` track automatically; `workflow_dispatch` takes `version_name`, `track` (default `internal`), `status` (`completed`/`draft`), `release_notes` (≤ 500 chars, de-DE + en-US) and `publish`.

## Release workflow behaviour
- One workflow only: `release-android.yml` (modelled on alfather's `release.yml`; do not add a duplicate).
- `versionCode = GITHUB_RUN_NUMBER` (monotonic; first manual upload was 5). Re-runs reuse the number, so start a new run after a successful upload.
- Missing `PLAY_SERVICE_ACCOUNT_JSON` → upload step skipped, `::notice::` plus summary line, run stays green. The AAB is always in the artifact `carlearn-release`.
- Validate changes with `actionlint .github/workflows/release-android.yml` (binary from `gh release download -R rhysd/actionlint -p '*windows_amd64.zip'`) and a dispatch run with `-f publish=false`.

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| `Signing secret for … missing` | Secret not set. Check with `gh secret list -R harrybin/CarLearn` |
| keytool `password was incorrect` / alias not found | Wrong `PLAY_UPLOAD_KEYSTORE_PASSWORD` or `PLAY_UPLOAD_KEY_ALIAS`. Read the alias again with `keytool -list` |
| Gradle `Failed to read key … from store` | `PLAY_UPLOAD_KEY_PASSWORD` differs, so try the store password |
| Play: `Package not found` | App not created in Play Console, or no manual first upload yet |
| Play: `The caller does not have permission` | Service account has no access to CarLearn (step 3) |
| Play: `Only releases with status draft may be created on draft app` | The Play app is not published yet; run with `-f status=draft` and roll out in the Play Console |
| Play: `Version code N has already been used` | Re-run of an uploaded run; start a new run (new run number) |
| Play: `APK signed with wrong key` | The upload cert registered in Play differs from the p12. Request an upload-key reset in Play Console |
