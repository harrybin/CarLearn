# ADR 005 – Generate and deliver learning packages via a Hermes agent plugin

- Status: Accepted
- Date: 2026-12-07

## Context

The user runs [Hermes Agent](https://github.com/NousResearch/hermes-agent) himself (Docker on a Raspberry Pi, ARM64) and talks to it on the go (e.g. via the AllFather app). He wants to send Hermes a Microsoft Learn URL. Hermes should generate a `.clpkg` from it that the CarLearn app downloads directly. ADR 002 (no third-party server services except the AI model via GitHub Copilot) and ADR 004 (TTS and MP3 in our own code) continue to apply. Hermes runs on the user's own hardware and is explicitly wanted. It therefore does not count as a third-party service.

## Research (Hermes source code, `NousResearch/hermes-agent`)

| Question | Result |
|---|---|
| Tools | `register(ctx)` in `__init__.py`; `ctx.register_tool(name, toolset, schema, handler, …)`. Handlers are synchronous and run in the agent thread. |
| Background jobs | No job API. Plugins start their own threads. Feedback is posted via `ctx.post_message(text)` (only within a handler thread, bound to the current conversation) or via `ctx.post_card(...)` (capability `conversation.cards`). |
| Skills | `ctx.register_skill(...)` or a folder `skills/<name>/SKILL.md` in the plugin. |
| Model requests | `ctx.llm.complete_structured(...)` via the auxiliary task `auxiliary.<task>`. The provider is configurable (`copilot`, `copilot-acp`). |
| Custom HTTP routes | Yes. `dashboard/manifest.json` with `api: plugin_api.py` exports a FastAPI `router`, mounted under `/api/plugins/<name>/`. The routes sit **behind the dashboard's auth gate** (gated mode as soon as it is not bound to loopback). |
| Auth for native clients | Gated REST accepts `Authorization: Bearer <access token>` from `POST /auth/password-login` (cookies) and `POST /auth/native/refresh`. AllFather uses the same path. |
| Data storage | `plugins.plugin_storage.plugin_data_dir(name)` under `$HERMES_HOME`, i.e. in the Docker volume `/opt/data`. Optionally, `working_directory` puts large files (packages, build files, caches) on a NAS; keys and job status stay in the volume. An unavailable directory leads to `503 workdir_unavailable`, never to a silent fallback. |
| Isolation | `plugins.isolation: host` buffers responses (60 s limit). For downloads of several hundred MB, the plugin needs `in_process`. |
| Installation in Docker | Plugin folder to `/opt/data/plugins/<name>/`, then `hermes plugins enable <name>`. The image is sealed (its own Python 3.14 venv without pip), runs as UID 10000 and uses `HOME=/opt/data`. |

## Decision

1. **Plugin `carlearn`** (`hermes-plugin/`):
   - Tools `carlearn_create_package`, `carlearn_job_status`, `carlearn_list_packages` and `carlearn_delete_package`.
   - A skill that requires the model to ask about the language.
   - Builds run in a background thread. The plugin reports progress and completion via `post_message` or `post_card`.
2. **The pipeline remains CarLearn Studio.** The plugin contains no pipeline logic of its own. It starts `carlearn_studio.pipeline.build_package` as a **subprocess** in its own uv venv with Python 3.12 on the volume. The Hermes venv is sealed and uses Python 3.14; sherpa-onnx is pinned to 1.12.40, lameenc provides ARM64 wheels. The subprocess only gets a minimal environment and not all Hermes secrets. The protocol is JSON Lines over stdout/stdin (`core/runner.py`).
3. **Signature:** the plugin re-signs every package with its own Ed25519 key (`keys/signing-ed25519.pem` in the plugin data folder). The app pins its fingerprint on first connect (TOFU) and verifies every package before import. If the key changes, the app warns and asks.
4. **Delivery:** authenticated dashboard routes under `/api/plugins/carlearn/`:
   - `info`, `signing-key`;
   - `packages`, `packages/{id}`, `packages/{id}/download` (stream, header `X-Content-SHA256`);
   - `jobs` (GET/POST), `jobs/{id}` (GET/DELETE).

   The app signs in like AllFather: password login, then bearer and native refresh. Tokens and password are stored AES-GCM-encrypted with an Android Keystore key. There is no separate port and no second login mechanism.
5. **Transport:** the app only allows HTTPS. Cleartext is blocked app-wide. `tailscale serve` in front of the dashboard is recommended. This works on the go and on the LAN, as long as Tailscale is active on the phone.
6. **AI model, configurable via `model_backend`:**
   - `copilot-sdk` (default): Studio uses the GitHub Copilot SDK. The SDK downloads the matching Copilot CLI runtime (`linux-arm64`) from the GitHub releases, verifies the SHA-256 and stores it under `/opt/data/.cache`. The token is the Hermes secret `CARLEARN_COPILOT_TOKEN` and does **not** belong in the image. The plugin passes it as `COPILOT_GITHUB_TOKEN` only to the Studio process.
   - `hermes`: Studio makes model requests via a stdin/stdout bridge to `ctx.llm`. The plugin discards every response whose provider is not `copilot`/`copilot-acp`. **Open:** `build_package` does not yet have an `llm=` parameter. Until Studio offers it, the runner reports a clear error message.
7. **Security:**
   - Source allowlist with default `learn.microsoft.com`: https only, port 443, no credentials, no IP literals. This protects against SSRF.
   - Package IDs are 32 hex characters, which prevents path traversal.
   - Size, count and quota limits; the oldest packages are deleted first.
   - Time limit per build.
   - Tokens are masked in logs and error messages.

## Alternatives

| Option | Why not |
|---|---|
| Separate HTTP server in the plugin (second port) | Requires its own auth, an additional exposed port, bypasses Hermes's auth gate |
| Send packages via messenger/file attachment | Size limits; a `.clpkg` does not reach the app's secure import |
| Install the pipeline into the Hermes venv | The venv is sealed (Python 3.14, no pip); sherpa-onnx 1.12.40 has no wheels for it |
| Copilot CLI via npm into the image | The image is read-only; the SDK includes a verified runtime download |

## Consequences

- The dashboard must run with an auth provider (Basic Auth) on a non-loopback address. The app reaches it only via HTTPS (Tailscale).
- New Hermes versions may change the plugin API. The Hermes calls are therefore encapsulated in `carlearn/__init__.py` and `dashboard/plugin_api.py`. The core (`carlearn/core`) is Hermes-free and fully tested.
- The first build takes longer: it downloads the Copilot runtime and the Piper voice (approx. 100 MB each) to the volume.
