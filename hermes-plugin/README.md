# LearnOnTheRoad plugin for Hermes Agent

Hermes plugin `carlearn`: builds signed LearnOnTheRoad learning packages (`.clpkg`) from Microsoft Learn URLs and serves
them to the LearnOnTheRoad app through the authenticated dashboard API.

- Installation (Docker), configuration, usage, troubleshooting: [docs/hermes.md](../docs/hermes.md)
- Decisions: [ADR 005](../docs/adr/005-hermes-plugin.md)
- Developer notes: [.github/skills/hermes-plugin/SKILL.md](../.github/skills/hermes-plugin/SKILL.md)

## Compatibility

The display name is LearnOnTheRoad; the installed plugin and Python loader package remain `carlearn`.
The `/api/plugins/carlearn` API, `carlearn_*` tools, `/carlearn` command/dashboard path, bundled skill ID,
`auxiliary.carlearn`, config entries and logger namespace remain stable for installed clients.
The package MIME type remains `application/vnd.carlearn.package+zip`.

Keep existing data directories, `.carlearn-workdir` markers, signing keys, job/package IDs and course IDs
(including `AB-730`) unchanged. Environment keys `CARLEARN_COPILOT_TOKEN`, `CARLEARN_SRC`,
`CARLEARN_STUDIO_HOME` and `CARLEARN_STUDIO_UI_LANGUAGE` retain their meaning. The installer's
`/opt/data/carlearn-src` staging path also remains compatible with existing update scripts.

New sidecars use `learnontheroad-studio` and `learnontheroad_studio.pipeline`; interpreter discovery and
the runner still accept an existing `carlearn-studio` / `carlearn_studio` installation.
`LearnOnTheRoadPlugin` and `LearnOnTheRoadService` are the current class names; `CarLearnPlugin` and
`CarLearnService` remain import aliases. No data migration or key rotation is performed.

## Languages (DE/EN)

Two separate language settings exist:

- **Course language** `language` (`de` | `en`): the language of the audiobook. Taken from the request, else from the
  Microsoft Learn locale in the URL (`/de-de/`, `/en-us/`); otherwise the model must ask the user.
- **Message language** (`de` | `en`): tool descriptions, chat messages, job states and errors.
  - Plugin setting `ui_language` (default `de`) for tool schemas, the skill command and chat messages.
  - Tool argument `ui_language` on `carlearn_create_package` overrides it per job (the model passes the user's language).
- Voice selection: tool argument / `POST /jobs` field `voice` (`female`/`male`), else plugin setting `voice`
  (`default` = original voice of the course language). It is stored with the job and passed to Studio as `--voice`.
  - Dashboard API: `Accept-Language` header on every route; `POST /jobs` also accepts `uiLanguage` in the body.
    Error responses carry `Content-Language`. `/info` returns localized `languages` and `uiLanguage`.
  - The job's message language is passed to Studio as `--ui-language` and `CARLEARN_STUDIO_UI_LANGUAGE`.

## Checks

```powershell
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```
