# CarLearn-Plugin für Hermes Agent

Hermes-Plugin `carlearn`: erzeugt aus Microsoft-Learn-URLs signierte CarLearn-Lernpakete (`.clpkg`) und stellt sie der
CarLearn-App über die authentifizierte Dashboard-API bereit.

- Installation (Docker, Raspberry Pi), Konfiguration, Bedienung, Fehlerbehebung: [docs/hermes.md](../docs/hermes.md)
- Entscheidungen: [ADR 005](../docs/adr/005-hermes-plugin.md)
- Entwicklerhinweise: [.github/skills/hermes-plugin/SKILL.md](../.github/skills/hermes-plugin/SKILL.md)

```powershell
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```
