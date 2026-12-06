# ADR 002 – Lokale Python-Pipeline ohne Server-Dienste („CarLearn Studio“)

- Status: Akzeptiert
- Datum: 2026-12-06
- Ersetzt: frühere Planung eines .NET-10-Backends auf Azure

## Kontext

Nutzerentscheidung vom 06.12.2026: *„keine Serverdienste außer dem KI-Modell durch GH-Copilot verwenden. TTS und MP3-Erstellung müssen in eigenem Code erfolgen. Erwäge Python, TypeScript oder anderes, was das kann.“*

Die Pipeline muss Learn-Seiten crawlen, mit dem GitHub Copilot SDK aufbereiten, Visuals rendern, Sprache synthetisieren, MP3 kodieren und ein signiertes `.clpkg` bauen. Das Copilot SDK benötigt die Copilot CLI als Laufzeit (Node-basiert) und ist für Desktop-Betriebssysteme gedacht.

## Optionen

| Kriterium | Python 3.12 (uv) auf dem PC | TypeScript/Node auf dem PC | Kotlin direkt auf dem Handy |
|---|---|---|---|
| GitHub Copilot SDK | Offizielles Paket `github-copilot-sdk` | Offizielles Paket | **Läuft nicht auf Android** (keine Copilot CLI) |
| Offline-TTS | sherpa-onnx (Wheels für Win/Linux/macOS), Piper-Stimmen | sherpa-onnx-node vorhanden, weniger verbreitet | sherpa-onnx-AAR möglich, aber Akku/Wärme/Laufzeit für Stunden Audio |
| MP3 (LAME) | `lameenc` (Wheels, kein ffmpeg nötig) | WASM/native Addons, wartungsintensiver | Android hat keinen MP3-Encoder; LAME per NDK |
| Bilder | Pillow, ausgereift | `sharp`/canvas, native Abhängigkeiten | Android Canvas möglich |
| Tests/Typen | pytest, mypy strict, ruff | vitest, tsc | JUnit |
| Verteilung | Wheel, optional PyInstaller-EXE | npm/pkg | Teil der App |

## Entscheidung

**CarLearn Studio in Python 3.12 mit uv unter `studio/`.** Studio läuft lokal auf dem PC des Nutzers (Standard: Windows im selben WLAN) und ist der einzige Ort, an dem ein externer Dienst genutzt wird: das KI-Modell über das GitHub Copilot SDK. Crawler (`httpx`, Allowlist `learn.microsoft.com`), Visual-Renderer (Pillow, Visuals als JSON), TTS (ADR 004), MP3 und Paketbau (Ed25519-Signatur) sind eigener Code.

Die App verbindet sich per QR-Pairing im lokalen WLAN (selbst-signiertes Zertifikat, Fingerprint-Pinning, Pairing-Token im Android Keystore), sendet die URL und lädt das fertige Paket. Zusätzlich gibt es Datei-Import für `.clpkg`.

## Konsequenzen

- Kein `backend/`, kein Azure (Speech, Container Apps, Key Vault), kein BYOK-Provider in der App.
- Gradle-Modul `core:studio` (statt `core:ai`): Pairing, Auftrag, Fortschritt, Download.
- CI: `studio-ci.yml` (uv, ruff, mypy strict, pytest mit Fake-Copilot; Matrix Windows/Linux/macOS), CodeQL für Kotlin + Python, `release-studio.yml`.
- Ohne laufenden PC kann kein neuer Kurs erzeugt werden; vorhandene Pakete funktionieren vollständig offline.
