# Security Policy

## Reporting vulnerabilities

Please **do not open public issues** or include vulnerability details in public
discussions. GitHub Private Vulnerability Reporting is currently disabled for
this repository, and no alternative private reporting channel has been
confirmed. The repository owner needs to enable a private reporting channel;
until then, please do not post sensitive details publicly.

Only the latest released version (app and Studio) is supported.

## Threat model (summary)

| Attack surface | Risk | Mitigation |
|---|---|---|
| Learning package `.clpkg` (file import, download from Studio) | Zip slip, zip bomb, tampered media, markup injection, path traversal | Path whitelist and canonical path check, size and count limits when extracting, SHA-256 per file, strict schema, markup ban, staging and atomic move ([package-format.md](docs/package-format.md)); Ed25519 signature from M2/M3 |
| Crawled content → AI | Prompt injection | Content delimited as data, strict output schema, visuals only as JSON without HTML/JS/SVG, re-validation in the app |
| Studio crawler | SSRF | Allowlist `https://learn.microsoft.com:443`, no credentials in URLs, redirects re-checked |
| App ↔ Studio (LAN) | MITM, foreign clients | TLS with self-signed certificate and **fingerprint pinning** from the QR code, pairing token in the Android Keystore, firewall only for the private profile |
| `ArtworkProvider` (exported) | Reading foreign files | Read-only; serves only images listed in the manifests of an installed course; paths validated |
| `MediaLibraryService` (exported) | Foreign controllers | Media3 default; custom commands only playback-related, no file or network operations |
| Network | Cleartext | `network_security_config`: no cleartext, system CAs only |
| Backups | Data exfiltration | `allowBackup=false`, data extraction rules exclude everything |
| Supply chain | Compromised dependencies | Dependabot (Gradle, uv, npm, Actions), CodeQL (Kotlin + Python, `security-extended`), uv lockfiles, R8 |
| Signing key | Theft | Play App Signing; upload key only as a secret in the `play-internal` environment, deleted in the workflow after the build |

Secrets never belong in the repository or in logs. `.gitignore` excludes `*.jks`, `*.keystore`, `*.p12`, `*.pfx`, `keystore.properties`, `.env` and `play-service-account.json`.
