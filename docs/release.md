# Release

## Android-App → Google Play (Internal Testing)

Das Release startet über einen Tag: `git tag v0.1.0 && git push origin v0.1.0` stößt `release-android.yml` an.

- `versionName` kommt aus dem Tag (ohne `v`), `versionCode` aus `GITHUB_RUN_NUMBER` (lokal: 1 / `0.1.0-dev`).
- Der Workflow verifiziert (ktlint, Lint, Tests, Kover) und baut dann das signierte **AAB** und **APK** mit R8 und Ressourcen-Shrinking.
- Upload auf den Play-Track **internal**, aber nur, wenn `PLAY_SERVICE_ACCOUNT_JSON` gesetzt ist. Danach folgt ein GitHub Release mit APK und AAB und automatischen Release Notes.

### Secrets (Repository; gelten auch im Environment `play-internal`)

| Secret | Inhalt | Stand |
|---|---|---|
| `PLAY_UPLOAD_KEYSTORE` | Upload-Keystore **PKCS12** (`upload-key-portable.p12`) als Base64 | gesetzt (06.12.2026) |
| `PLAY_UPLOAD_KEYSTORE_PASSWORD` | Passwort des Keystores | setzt der Nutzer |
| `PLAY_UPLOAD_KEY_ALIAS` | Alias des Schlüssels im Keystore | setzt der Nutzer |
| `PLAY_UPLOAD_KEY_PASSWORD` | Key-Passwort (bei PKCS12 meist = Keystore-Passwort) | setzt der Nutzer |
| `PLAY_SERVICE_ACCOUNT_JSON` | JSON-Key des Service-Accounts `play-publisher` | siehe unten |

Der Workflow dekodiert den Keystore nach `$RUNNER_TEMP/upload.p12`. Mit `keytool -storetype PKCS12` prüft er vorher, ob Passwort und Alias passen. Der Gradle-`signingConfig` setzt `storeType = pkcs12`; mit `CARLEARN_KEYSTORE_TYPE=jks` lässt sich das überschreiben. Die Datei wird nach dem Build gelöscht. **Keystores (`*.p12`, `*.jks`, …) gehören nie ins Repo**, `.gitignore` schließt sie aus.

Secrets setzen, ohne dass Werte in Verlauf oder Log landen:

```powershell
Remove-Item Env:\GH_TOKEN,Env:\GITHUB_TOKEN -ErrorAction SilentlyContinue
# Keystore (Pfad anpassen)
[Convert]::ToBase64String([IO.File]::ReadAllBytes('C:\Pfad\zu\upload-key-portable.p12')) | gh secret set PLAY_UPLOAD_KEYSTORE -R harrybin/CarLearn
# Alias auslesen (fragt nach dem Keystore-Passwort)
& 'C:\Program Files\Android\openjdk\jdk-21.0.8\bin\keytool.exe' -list -storetype PKCS12 -keystore 'C:\Pfad\zu\upload-key-portable.p12'
# Passwörter und Alias interaktiv
foreach ($name in 'PLAY_UPLOAD_KEYSTORE_PASSWORD','PLAY_UPLOAD_KEY_PASSWORD','PLAY_UPLOAD_KEY_ALIAS') {
    $v = Read-Host -AsSecureString $name
    [Net.NetworkCredential]::new('', $v).Password | gh secret set $name -R harrybin/CarLearn
}
gh secret list -R harrybin/CarLearn
```

Lokal signiert Gradle, wenn die Umgebungsvariablen `CARLEARN_KEYSTORE_PATH`, `CARLEARN_KEYSTORE_PASSWORD`, `CARLEARN_KEY_ALIAS` und `CARLEARN_KEY_PASSWORD` gesetzt sind (optional `CARLEARN_KEYSTORE_TYPE`, Standard `pkcs12`). Ohne sie entsteht ein unsigniertes Release-APK.

### Service-Account (`PLAY_SERVICE_ACCOUNT_JSON`)

Der Service-Account existiert schon aus Alfather: Google-Cloud-Projekt `rising-field-516422-s3`, Account `play-publisher`. Für CarLearn:

1. **Key als Secret setzen.** Es gibt zwei Wege:
   - *Neuer Key (empfohlen):* Google Cloud Console → IAM → Service Accounts → `play-publisher` → Keys → „Add key“ → JSON. Danach die Datei sofort setzen und löschen:

     ```powershell
     Get-Content -Raw 'C:\Pfad\zu\play-publisher.json' | gh secret set PLAY_SERVICE_ACCOUNT_JSON -R harrybin/CarLearn
     Remove-Item 'C:\Pfad\zu\play-publisher.json'
     ```

   - *Vorhandenen Key wiederverwenden:* Liegt die JSON-Datei noch lokal vor, denselben Befehl verwenden. Aus dem alfather-Repo lässt sich ein Secret nicht auslesen.
2. **CarLearn für den Service-Account freigeben:** Play Console → Nutzer und Berechtigungen → `play-publisher@rising-field-516422-s3.iam.gserviceaccount.com` → App-Berechtigungen → **CarLearn hinzufügen**. Rechte: Releases in Test-Tracks verwalten, App-Informationen ansehen.
3. **Das erste AAB manuell hochladen.** Die Play Developer API kann keine Apps anlegen und lädt erst hoch, wenn es mindestens einen Release gibt. Deshalb erst `release-android` per `workflow_dispatch` laufen lassen (ohne `PLAY_SERVICE_ACCOUNT_JSON` wird der Upload übersprungen). Dann `app-release.aab` aus den Build-Artefakten bzw. dem GitHub Release in Play Console → Testen → Interner Test manuell hochladen. Ab dem nächsten Tag übernimmt der Workflow.

### Einmalig in der Play Console

1. App „CarLearn“ anlegen (Paket `de.harrybin.carlearn`, Developer-Account wie Alfather).
2. **Play App Signing** aktivieren und `upload-key-portable.p12` als Upload-Key registrieren. Das Zertifikat erzeugt `keytool -exportcert -rfc -storetype PKCS12 -keystore upload-key-portable.p12 -alias <alias>`.
3. Das erste AAB **manuell** hochladen (siehe oben). Die Play API erlaubt den Upload erst danach.
4. Internal Testing: Testerliste (≤ 100 E-Mails) und Opt-in-Link.
5. Store-Listing de/en mit `docs/design/play-icon-512.png` und `docs/design/feature-graphic-1024x500.png`, dazu Screenshots von Handy und Android Auto.
6. Data Safety: keine Datenerhebung, kein Tracking (siehe [privacy.md](privacy.md)). Datenschutz-URL über GitHub Pages: `https://harrybin.github.io/CarLearn/privacy`.
7. Content Rating, Zielgruppe.
8. Android Auto: Für Internal Testing genügt die DHU oder „Unbekannte Quellen“. Für Closed Testing und Production muss die App die Android-Auto-Qualitätsprüfung bestehen ([android-auto.md](android-auto.md)).

## CarLearn Studio

Ein Tag `studio-v0.2.0` stößt `release-studio.yml` an. Der Workflow baut Wheel und sdist sowie eine Windows-EXE mit PyInstaller und hängt alles an ein GitHub Release.
