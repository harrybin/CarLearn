# CarLearn plugin for Hermes Agent

Hermes plugin `carlearn`: builds signed CarLearn learning packages (`.clpkg`) from Microsoft Learn URLs and serves them to
the CarLearn app through the authenticated dashboard API.

- Installation (Docker, Raspberry Pi), configuration, usage, troubleshooting: [docs/hermes.md](../docs/hermes.md)
- Decisions: [ADR 005](../docs/adr/005-hermes-plugin.md)
- Developer notes: [.github/skills/hermes-plugin/SKILL.md](../.github/skills/hermes-plugin/SKILL.md)

## Languages (DE/EN)

Two separate language settings exist:

- **Course language** `language` (`de` | `en`): the language of the audiobook. Taken from the request, else from the
  Microsoft Learn locale in the URL (`/de-de/`, `/en-us/`); otherwise the model must ask the user.
- **Message language** (`de` | `en`): tool descriptions, chat messages, job states and errors.
  - Plugin setting `ui_language` (default `de`) for tool schemas, the skill command and chat messages.
  - Tool argument `ui_language` on `carlearn_create_package` overrides it per job (the model passes the user's language).
  - Dashboard API: `Accept-Language` header on every route; `POST /jobs` also accepts `uiLanguage` in the body.
    Error responses carry `Content-Language`. `/info` returns localized `languages` and `uiLanguage`.
  - The job's message language is passed to Studio as `--ui-language` and `CARLEARN_STUDIO_UI_LANGUAGE`.

## Checks

```powershell
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```
