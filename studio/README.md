# CarLearn Studio

Local content pipeline (Python 3.12, uv) that turns a Microsoft Learn URL into a signed `.clpkg` course package for the CarLearn app. It runs on your PC. Copilot (GitHub Copilot SDK) is its only remote service. See [docs/studio.md](../docs/studio.md) and [ADR 002](../docs/adr/002-local-python-studio.md).

The pipeline uses the Learn Catalog and unit pages, tool-free Copilot JSON
generation, local Pillow visuals, offline Piper speech and LAME MP3. Packages
are Ed25519-signed, including their cue hashes. German and English are supported;
the URL locale supplies the default language. Ambiguous URLs require a language.

```powershell
cd studio
uv sync
uv run carlearn-studio --help
uv run carlearn-studio build "https://learn.microsoft.com/de-de/credentials/certifications/ai-business-professional/" --language de -o course.clpkg
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```

For phone pairing, run `carlearn-studio serve` with `--host` set to a specific
private IPv4 address of this PC. The console displays a one-time QR URI. The
phone pins its certificate fingerprint and obtains the signing public key over
that connection. The default listener is loopback-only, port 8765.

The first synthesis downloads and verifies the pinned voice archive; subsequent
synthesis is offline. Copilot must be signed in locally. Tests use recorded
responses and block external network connections. The shared Python API is
documented in [docs/studio.md](../docs/studio.md#library-api).

Sherpa ONNX 2 no longer includes Piper's eSpeak frontend. Studio uses the bundled
`espeakng-loader` library through `phonemizer-fork`, selects the language from
the voice model, and supplies phoneme codepoints to Sherpa's `GenerationConfig`.
No system eSpeak installation or network service is needed for synthesis.
