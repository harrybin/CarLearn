# CarLearn Studio

CarLearn Studio ist die lokale Content-Pipeline. Sie läuft in Python 3.12 (uv) auf dem PC im selben WLAN wie das Handy ([ADR 002](adr/002-local-python-studio.md)). Ein Server oder Cloud-Dienst ist nicht nötig. Einzige Ausnahme ist das KI-Modell über das **GitHub Copilot SDK** (`github-copilot-sdk`), das die lokal installierte Copilot CLI und das GitHub-Login des Nutzers verwendet.

| Bereich | Umsetzung | Meilenstein |
|---|---|---|
| CLI | `carlearn-studio build <url>`, `carlearn-studio serve` | Gerüst M0 |
| URL-Allowlist (SSRF) | `carlearn_studio.allowlist`: nur `https://learn.microsoft.com`, Port 443, ohne Credentials | M0 ✓ |
| Crawler | httpx, robots.txt, Rate-Limit, Learn Catalog API + HTML-Fallback | M2 |
| KI | Copilot SDK, JSON-Schema-validiert, Fake-Copilot für Tests | M2 |
| Visuals | Pillow-Renderer für Visual-JSON (kein Mermaid-CLI, kein HTML) | M2 (Prototyp: `tools/sample`) |
| TTS | sherpa-onnx + Piper `de_DE-thorsten-high` (CC0), offline | M2 (Prototyp: `tools/sample`) |
| MP3 | `lameenc` 24 kHz mono 64 kbit/s, `mutagen` ID3-Kapitel | M2 (Prototyp: `tools/sample`) |
| Signatur | Ed25519 über das Manifest | M2 |
| Pairing + API | HTTPS mit selbst-signiertem Zertifikat, QR-Code `carlearn://pair?host=&port=&fp=&token=`, Fingerprint-Pinning in der App | M3 |

## Entwicklung

## Bibliotheks-API

CLI, HTTPS-Auftrag und Hermes-Integration verwenden dieselbe synchrone API:

```python
from pathlib import Path
from carlearn_studio.pipeline import BuildResult, ProgressEvent, build_package
from carlearn_studio.language import detect_language

result = build_package(url, language="de", out_dir=Path("output"), progress=on_progress, cancel=stop_event)
```

`progress` ist optional `Callable[[ProgressEvent], None]`; das optionale `cancel`
ist ein `threading.Event`. `ProgressEvent` liefert `stage`, `progress` (0–100),
`message`, `completed` und `total`. Fehler und Abbruch werden als Exceptions
gemeldet, niemals als erfolgreiches Ergebnis.
`BuildResult` liefert `package_path`, `sha256`, `title`, `language`,
`duration_ms` und `chapter_count`.
`detect_language(url)` liefert den Sprachcode eines expliziten Learn-Locales
(z. B. `de` oder `en`) oder `None`; eine unbekannte Sprache muss beim Auftrag
ausgewählt werden. Zunächst unterstützt die Sprachsynthese Deutsch und Englisch.
Die öffentliche Signatur ist festgelegt; die Pipeline-Implementierung folgt im
selben Meilenstein. Fremde Domains sind weiterhin durch die Allowlist gesperrt.

```powershell
cd studio
uv sync
uv run carlearn-studio --help
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```

Die CI (`studio-ci.yml`) führt diese Prüfungen unter Windows, Linux und macOS aus. Tests laufen **ohne Netz und ohne echte KI**: Copilot wird durch einen Fake ersetzt, Learn-Seiten durch Fixtures. Die Coverage-Schwelle liegt bei 80 %.

## Pairing (M3, geplant)

1. `carlearn-studio serve` erzeugt beim ersten Start ein selbst-signiertes TLS-Zertifikat und einen Ed25519-Schlüssel (unter `%LOCALAPPDATA%\carlearn\`) und zeigt einen QR-Code an.
2. Der QR-Code enthält Host, Port, den SHA-256-Fingerprint des Zertifikats und ein Einmal-Pairing-Token. Die App parst ihn mit `core:studio/PairingPayload`.
3. Die App pinnt den Fingerprint und speichert das Token im Android Keystore. Jeder spätere Auftrag nutzt das Token als Bearer-Token.
4. Die Firewall-Freigabe gilt nur für das private Netzwerkprofil.
