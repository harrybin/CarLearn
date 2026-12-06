# Security Policy

## Melden von Schwachstellen

Bitte **keine öffentlichen Issues** für Sicherheitslücken. Nutze stattdessen [GitHub Private Vulnerability Reporting](https://github.com/harrybin/CarLearn/security/advisories/new). Wir antworten innerhalb von 7 Tagen.

Unterstützt wird jeweils die neueste veröffentlichte Version (App und Studio).

## Bedrohungsmodell (Kurzfassung)

| Angriffsfläche | Risiko | Gegenmaßnahme |
|---|---|---|
| Lernpaket `.clpkg` (Datei-Import, Download von Studio) | Zip-Slip, Zip-Bomb, manipulierte Medien, Markup-Injection, Path Traversal | Pfad-Whitelist und Prüfung des kanonischen Pfads, Größen- und Anzahl-Limits beim Entpacken, SHA-256 je Datei, strenges Schema, Markup-Verbot, Staging und atomares Verschieben ([package-format.md](docs/package-format.md)); Ed25519-Signatur ab M2/M3 |
| Gecrawlte Inhalte → KI | Prompt Injection | Inhalte als Daten abgegrenzt, Ausgabeschema strikt, Visuals nur als JSON ohne HTML/JS/SVG, erneute Validierung in der App |
| Studio-Crawler | SSRF | Allowlist `https://learn.microsoft.com:443`, keine Credentials in URLs, Redirects erneut prüfen |
| App ↔ Studio (LAN) | MITM, fremde Clients | TLS mit selbst-signiertem Zertifikat und **Fingerprint-Pinning** aus dem QR-Code, Pairing-Token im Android Keystore, Firewall nur für das private Profil |
| `ArtworkProvider` (exported) | Auslesen fremder Dateien | Nur lesend; liefert ausschließlich in Manifesten gelistete Bilder eines installierten Kurses; Pfade validiert |
| `MediaLibraryService` (exported) | Fremde Controller | Media3-Standard; Custom Commands nur Wiedergabe-bezogen, keine Datei- oder Netzwerkoperationen |
| Netzwerk | Cleartext | `network_security_config`: kein Cleartext, nur System-CAs |
| Backups | Datenabfluss | `allowBackup=false`, Data-Extraction-Rules schließen alles aus |
| Supply Chain | kompromittierte Abhängigkeiten | Dependabot (Gradle, uv, Actions), CodeQL (Kotlin + Python, `security-extended`), Secret Scanning + Push Protection, uv-Lockfile, R8 |
| Signierschlüssel | Diebstahl | Play App Signing; Upload-Key nur als Secret im Environment `play-internal`, im Workflow nach dem Build gelöscht |

Secrets gehören nie ins Repository oder in Logs. `.gitignore` schließt `*.jks`, `*.keystore`, `*.p12`, `*.pfx`, `keystore.properties`, `.env` und `play-service-account.json` aus.
