# CarLearn Studio

Local content pipeline (Python 3.12, uv) that turns a Microsoft Learn URL into a signed `.clpkg` course package for the CarLearn app. It runs on your PC. Copilot (GitHub Copilot SDK) is its only remote service. See [docs/studio.md](../docs/studio.md) and [ADR 002](../docs/adr/002-local-python-studio.md).

Status: **M0 scaffold**. The CLI and the URL allowlist exist; the pipeline follows in M2 and the pairing server in M3.

```powershell
cd studio
uv sync
uv run carlearn-studio --help
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```
