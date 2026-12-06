# Release

## Android-App → Google Play (Internal Testing)

Das Release startet über einen Tag: `git tag v0.1.0 && git push origin v0.1.0` stößt `release-android.yml` an.

- `versionName` kommt aus dem Tag (ohne `v`), `versionCode` aus `GITHUB_RUN_NUMBER` (lokal: 1 / `0.1.0-dev`).
- Der Workflow verifiziert (ktlint, Lint, Tests, Kover) und baut dann das signierte **AAB** und **APK** mit R8 und Ressourcen-Shrinking.
- Upload auf den Play-Track **internal**, aber nur, wenn `PLAY_SERVICE_ACCOUNT_JSON` gesetzt ist. Danach folgt ein GitHub Release mit APK und AAB und automatischen Release Notes.

### Secrets (Environment `play-internal`)

| Secret | Inhalt |
|---|---|
| `PLAY_UPLOAD_KEYSTORE` | Upload-Keystore (`.jks`) als Base64 (`[Convert]::ToBase64String([IO.File]::ReadAllBytes("upload.jks"))`) |
| `PLAY_UPLOAD_KEYSTORE_PASSWORD` | Keystore-Passwort |
| `PLAY_UPLOAD_KEY_ALIAS` | Key-Alias |
| `PLAY_UPLOAD_KEY_PASSWORD` | Key-Passwort |
| `PLAY_SERVICE_ACCOUNT_JSON` | JSON-Schlüssel eines Service-Accounts mit Release-Rechten in der Play Console |

Lokal signiert Gradle, wenn die Umgebungsvariablen `CARLEARN_KEYSTORE_PATH`, `CARLEARN_KEYSTORE_PASSWORD`, `CARLEARN_KEY_ALIAS` und `CARLEARN_KEY_PASSWORD` gesetzt sind. Ohne sie entsteht ein unsigniertes Release-APK.

### Einmalig in der Play Console

1. App „CarLearn“ anlegen (Paket `de.harrybin.carlearn`, Developer-Account wie Alfather).
2. **Play App Signing** aktivieren und den Upload-Key registrieren.
3. Das erste AAB **manuell** hochladen. Die Play API erlaubt den Upload erst danach.
4. Internal Testing: Testerliste (≤ 100 E-Mails) und Opt-in-Link.
5. Store-Listing de/en mit `docs/design/play-icon-512.png` und `docs/design/feature-graphic-1024x500.png`, dazu Screenshots von Handy und Android Auto.
6. Data Safety: keine Datenerhebung, kein Tracking (siehe [privacy.md](privacy.md)). Datenschutz-URL über GitHub Pages: `https://harrybin.github.io/CarLearn/privacy`.
7. Content Rating, Zielgruppe.
8. Android Auto: Für Internal Testing genügt die DHU oder „Unbekannte Quellen“. Für Closed Testing und Production muss die App die Android-Auto-Qualitätsprüfung bestehen ([android-auto.md](android-auto.md)).

## CarLearn Studio

Ein Tag `studio-v0.2.0` stößt `release-studio.yml` an. Der Workflow baut Wheel und sdist sowie eine Windows-EXE mit PyInstaller und hängt alles an ein GitHub Release.
