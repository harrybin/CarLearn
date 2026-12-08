---
name: hermes-plugin
description: Change, test, review or install the LearnOnTheRoad Hermes-Agent plugin (hermes-plugin/) and its app counterpart core:hermes. Use when touching plugin tools, the dashboard API, job/storage/signing logic, the in-container installer, or the Hermes import UI in the app.
---

# LearnOnTheRoad Hermes plugin

Read `docs/hermes.md` (usage, Docker install, API) and `docs/adr/005-hermes-plugin.md` (decisions) first.

## Layout
- `hermes-plugin/carlearn/__init__.py` – the only module that talks to Hermes (`register(ctx)`, tool handlers, cards, `get_secret`). Keep Hermes imports lazy, inside functions.
- `hermes-plugin/carlearn/core/` – Hermes-free logic:
  - `urls` – SSRF guard (`validate_source_url`)
  - `language` – explicit > URL locale > ask
  - `jobs` – file-backed jobs shared by gateway and dashboard processes
  - `store` – quota and eviction
  - `package` – validation and Ed25519 signing
  - `fsutil` – `check_id`, atomic writes, locks
  - `builder` + `runner` – the Studio subprocess and its line protocol
  - `settings`
  - `service` – facade for tools and API
- `hermes-plugin/carlearn/dashboard/plugin_api.py` – FastAPI router that Hermes mounts at `/api/plugins/carlearn/*` behind dashboard auth.
- `hermes-plugin/carlearn/skills/carlearn/SKILL.md` – the skill Hermes' model reads (language question, error handling).
- `hermes-plugin/scripts/`:
  - `install-in-container.sh` – installer; keep LF line endings.
  - `verify_hermes.py` – live API check.
- App: `core/hermes` (client, Keystore token store, TOFU key pinning, signature check) and `feature/library/.../HermesScreen.kt`.

## Checks
```powershell
cd hermes-plugin; uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
.\gradlew.bat :core:hermes:testDebugUnitTest :feature:library:testDebugUnitTest ktlintCheck
```
The tests use fakes for the Hermes API and the Studio pipeline, with no network access. The coverage gate is 80 %. CI: `.github/workflows/hermes-plugin-ci.yml`.

## Rules
- **Language:** `carlearn_create_package` must reject a missing language with `language_required` unless the URL locale gives one. The tool description and the bundled skill must keep telling the model to ask the user first.
- **DE/EN (`core/i18n.py`):**
  - Every user-facing text lives in the `_DE`/`_EN` catalogs (same keys; a test enforces this). Raise errors via `XxxError.of(key, **params)` (a `LocalizedError`; `str()` stays German) and render with `render(exc, lang)` / `ServiceError.to_dict(lang)`.
  - `language` = course (audio) language; `ui_language` / `uiLanguage` / `Accept-Language` = message language only. Resolve with `LearnOnTheRoadService.ui_language()` (legacy alias `CarLearnService`); fallback is the `ui_language` setting (default `de`).
  - The job stores `ui_language` and passes it to Studio (`--ui-language`, `CARLEARN_STUDIO_UI_LANGUAGE`); the runner only forwards it if `build_package` accepts `ui_language`.
  - Runner errors travel as `key`/`params` JSON so the plugin can re-render them; only `RUNNER_ERROR_KEYS` are accepted.
- **Untrusted input:**
  - URLs go through `validate_source_url`: https only, host allowlist, no IPs, ports or userinfo.
  - Package and job ids must pass `check_id` before they touch the filesystem.
  - Resolved paths must stay inside the data dir.
- **Secrets:**
  - Read the Copilot token only via `get_secret`.
  - Pass it only to the Studio subprocess, as `COPILOT_GITHUB_TOKEN`.
  - Never log it, and run every error text through `redact()`.
  - The subprocess gets a minimal env (`_BASE_ENV` + `extra_env`), not Hermes' env.
- **Limits:**
  - Quota, max package size, max packages, concurrent jobs and timeouts stay enforced server-side.
  - The app enforces its own download size cap and SHA-256 check.
- **Storage (`working_directory`, `core/workdir.py`):**
  - Empty = old layout under the plugin data dir. Set = large files only (`packages/`, `work/<job>/` incl. Studio `TMPDIR`, `studio-cache/`); keys, job JSON and `studio-home/` (Studio's key) stay in the data dir.
  - A configured dir must exist, contain `.carlearn-workdir`, hold nothing but project entries (`OWN_ENTRIES`; strict whitelist, NAS system entries count as foreign) and pass a write probe; otherwise raise `workdir_unavailable` (503). Never create it, never fall back to local storage, never delete or migrate data.
  - `LearnOnTheRoadService.__init__` must not touch the working dir, so registration and `/info` survive an NAS outage.
- **Model:** only GitHub Copilot: the Copilot SDK in the sidecar, or Hermes only if its provider is Copilot. No other AI or cloud services.
- **Studio:**
  - Never reimplement pipeline logic here; prefer `learnontheroad_studio.pipeline.build_package`, retaining the legacy `carlearn_studio` fallback for installed hosts.
  - sherpa-onnx stays pinned at 1.12.40; the installer asserts it.
- **API compatibility:**
  - The app parses camelCase JSON from `/info`, `/packages` and `/jobs`.
  - Bump `apiVersion` in `/info` for breaking changes.
  - Update `core:hermes` and its MockWebServer tests together.
- **App side:**
  - HTTPS only.
  - Tokens only in `AndroidHermesStore` (Keystore AES-GCM).
  - Verify Ed25519 against the pinned key before handing the file to the normal `PackageImporter`.

## Live test against a real Hermes (local Docker)
```powershell
docker run -d --name clhermes -p 19119:9119 -v clhermes-data:/opt/data -e HERMES_DASHBOARD=1 `
  -e HERMES_DASHBOARD_BASIC_AUTH_USERNAME=carlearn -e HERMES_DASHBOARD_BASIC_AUTH_PASSWORD=test-pass-123 `
  -e HERMES_DASHBOARD_BASIC_AUTH_SECRET=0123456789abcdef0123456789abcdef nousresearch/hermes-agent:latest gateway run
docker exec -u root clhermes mkdir -p /opt/data/carlearn-src
docker cp hermes-plugin clhermes:/opt/data/carlearn-src/hermes-plugin; docker cp studio clhermes:/opt/data/carlearn-src/studio
docker exec -u root clhermes chown -R hermes:hermes /opt/data/carlearn-src
docker exec -u hermes clhermes sh /opt/data/carlearn-src/hermes-plugin/scripts/install-in-container.sh
docker restart clhermes; python hermes-plugin\scripts\verify_hermes.py http://127.0.0.1:19119 carlearn test-pass-123
docker rm -f clhermes; docker volume rm clhermes-data
```
- Always use `docker exec -u hermes`; a root shell has `HOME=/root`.
- Granting `conversation.cards` needs `docker exec -it`.
- Never install on the user's Hermes/Docker host without asking.
