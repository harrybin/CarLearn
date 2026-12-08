# LearnOnTheRoad via Hermes

The loader name `carlearn`, API/tool/config names and existing storage paths
remain stable for installed hosts ([ADR 006](adr/006-learnontheroad-rename.md)).
Only the branding and preferred Studio module/tool names change.

With the Hermes plugin `carlearn`, learning packages can be created on the go: you send your self-hosted
[Hermes Agent](https://github.com/NousResearch/hermes-agent) a Microsoft Learn URL. Hermes builds a
signed `.clpkg` in the background, and the LearnOnTheRoad app downloads it directly. After that it is available on the phone, with optional Android Auto playback like any other package.
Decisions and research: [ADR 005](adr/005-hermes-plugin.md).

```mermaid
flowchart LR
  U[You, e.g. via AllFather] -- "URL + language" --> H[Hermes agent]
  H -- carlearn_create_package --> P[Plugin carlearn]
  P -- subprocess --> S[learnontheroad_studio<br/>Crawler · Copilot SDK · Piper · lameenc]
  S -- signed .clpkg --> V[(/opt/data/plugin-data/carlearn)]
  A[LearnOnTheRoad app] -- "HTTPS + Bearer<br/>/api/plugins/carlearn/*" --> H
  V --> A
```

| Component | Location |
|---|---|
| Plugin (tools, skill, dashboard API) | `hermes-plugin/carlearn/` |
| Installation script for the container | `hermes-plugin/scripts/install-in-container.sh` |
| Verification script for the installation | `hermes-plugin/scripts/verify_hermes.py` |
| App client | `core/hermes/`, UI in `feature/library/HermesScreen.kt` |

External services: only GitHub Copilot via the Copilot SDK. Crawler, speech synthesis (sherpa-onnx + Piper), MP3 (lameenc)
and signature (Ed25519) run locally in the Hermes container.

## Usage

### Via chat: "Send Hermes the URL"

> Mach mir ein LearnOnTheRoad-Paket aus https://learn.microsoft.com/de-de/training/paths/copilot/

- **Language:** German (`de`) or English (`en`). If the URL contains a locale such as `/de-de/` or `/en-us/`, it is
  used. If it is missing and you do not name a language, **Hermes asks** before building. The tool rejects jobs without
  a language with `language_required`, and the model then asks back.
- **Source:** by default only `learn.microsoft.com` (courses, learning paths, modules).
- **Duration:** depending on scope, a build takes several minutes. Hermes reports progress on request
  ("How far along is the LearnOnTheRoad package?" → `carlearn_job_status`). At the end, a message arrives with title, duration and the
  note **"available in LearnOnTheRoad"** ("in LearnOnTheRoad verfügbar"), plus a card in the dashboard.
- **More commands:** "Which LearnOnTheRoad packages are there?" (`carlearn_list_packages`), "Delete the AZ-900 package"
  (`carlearn_delete_package`).

### In the app

<img src="images/phone-hermes-settings.png" alt="Android app Hermes connection settings with empty address, username and password fields" width="300">

The phone app currently has no separate global settings page. This is the
optional Hermes connection setup, captured on an emulator without credentials.

1. Library → cloud icon **Packages from Hermes** ("Pakete von Hermes").
2. **Connect to Hermes** ("Mit Hermes verbinden"): address (e.g. `https://hermes.tailnet-name.ts.net`), user and password of the
   Hermes dashboard. The password is not stored, only the tokens (encrypted, Android Keystore).
3. On first connect, the app remembers Hermes's **signing key** (trust on first use). The first
   16 characters of the fingerprint are shown under **Key:** ("Schlüssel:"). Compare them once with the value from
   `verify_hermes.py` (section Verification).
4. **Download** ("Laden") downloads a package, checks SHA-256 and the Ed25519 signature against the remembered key and imports it via
   the normal, strictly validating `.clpkg` import.
5. **New learning package** ("Neues Lernpaket"): enter a URL, choose a language (prefilled from the URL), **Create on Hermes** ("Auf Hermes erstellen"). The progress
   appears in the list.

If the key changes (e.g. the volume was recreated), the app warns with **Signing key changed** ("Signaturschlüssel geändert"). Only trust the
new key if you caused the change yourself.

## Installation in your own Hermes Docker container

This guide is self-contained. Tested with `nousresearch/hermes-agent:latest` (v0.23.6) and the Hermes data volume
at `/opt/data`. Works on `arm64` (64-bit OS) and `amd64` Docker hosts.

Placeholders: `hermes` = name of the container (`docker ps`), `~/LearnOnTheRoad` = checkout on the host.

### 1. Prerequisites

- Hermes runs as a container with a persistent volume at `/opt/data`.
- On the host: `git`, Docker, and for HTTPS access from the app [Tailscale](https://tailscale.com/) (recommended).
- About 1.5 GB free on the volume (Python 3.12, Studio dependencies, Copilot runtime, Piper voices, packages).
- A GitHub account with a Copilot license.

### Install from a GitHub release

Every `release-all` release (see [release.md](release.md#all-products--google-play-testing--gated-production)) attaches
one Hermes bundle `learnontheroad-hermes-plugin-<version>.tar.gz` and `SHA256SUMS.txt`. The bundle contains the plugin
directory `carlearn/`, `install.sh`, the Studio wheel `learnontheroad_studio-<studio version>-py3-none-any.whl` and
`learnontheroad_studio-constraints.txt` (versions locked by `studio/uv.lock`); `install.sh` installs from these files
without further downloads.

One line on the Docker host replaces steps 2 and 3 (prerequisites from step 1 apply; continue with step 4). It reads the
bundle name from the latest release's `SHA256SUMS.txt` and verifies the bundle before extracting anything:

```bash
docker exec -u hermes hermes sh -c 'set -e; cd "$(mktemp -d)"; u=https://github.com/harrybin/LearnOnTheRoad/releases/latest/download; curl -fsSL --proto =https -O "$u/SHA256SUMS.txt"; f=$(grep -o "learnontheroad-hermes-plugin-[0-9.]*\.tar\.gz$" SHA256SUMS.txt); curl -fsSL --proto =https -O "$u/$f"; grep "  $f$" SHA256SUMS.txt | sha256sum -c -; tar -xzf "$f"; sh install.sh'
```

Pinned version (each release's notes contain this command with the version filled in):

```bash
docker exec -u hermes hermes sh -c 'set -e; cd "$(mktemp -d)"; u=https://github.com/harrybin/LearnOnTheRoad/releases/download/vX.Y.Z; f=learnontheroad-hermes-plugin-X.Y.Z.tar.gz; curl -fsSL --proto =https -O "$u/SHA256SUMS.txt" -O "$u/$f"; grep "  $f$" SHA256SUMS.txt | sha256sum -c -; tar -xzf "$f"; sh install.sh'
```

With a repository checkout in the container, `sh hermes-plugin/scripts/install-in-container.sh --from-release latest`
(or `vX.Y.Z`) downloads and verifies the same bundle and installs from it. The checksums come from the same GitHub
release over HTTPS: they detect corrupted or mixed-up downloads, not a compromised release. Plugin ID, data and
configuration stay `carlearn`, so updating with a newer release keeps token, signing key and packages.

Native Hermes install: `hermes plugins install` only clones Git sources (`owner/repo/subdirectory`, optional
`--ref <40-char commit SHA>`); it does not install release archives and does not set up the Studio sidecar that the
plugin needs (`python_runtime: external`). `hermes plugins install harrybin/LearnOnTheRoad/hermes-plugin/carlearn`
would therefore deliver only the plugin code; use the installer above instead.

### 2. Copy the sources into the container

```bash
git clone https://github.com/harrybin/LearnOnTheRoad.git ~/LearnOnTheRoad   # or: cd ~/LearnOnTheRoad && git pull
cd ~/LearnOnTheRoad
git checkout harrybin-hermes-plugin                              # until the branch is merged
docker exec -u root hermes rm -rf /opt/data/carlearn-src
docker exec -u root hermes mkdir -p /opt/data/carlearn-src
docker cp hermes-plugin hermes:/opt/data/carlearn-src/hermes-plugin
docker cp studio        hermes:/opt/data/carlearn-src/studio
docker exec -u root hermes chown -R hermes:hermes /opt/data/carlearn-src
```

### 3. Install plugin and Studio

```bash
docker exec -u hermes hermes sh /opt/data/carlearn-src/hermes-plugin/scripts/install-in-container.sh
```

The script is idempotent and writes only to the volume (survives image updates):

- installs `uv` (pinned, SHA-256-verified) to `/opt/data/.local/bin`,
- installs `learnontheroad_studio` as a uv tool with its own Python 3.12 and the versions from `studio/uv.lock`
  (including the pinned **sherpa-onnx** release used by the Piper frontend; without a pin the script aborts),
- pre-downloads the GitHub Copilot runtime for the Copilot SDK,
- copies the plugin to `/opt/data/plugins/carlearn` and enables it (`hermes plugins enable carlearn`).

Important: always use `-u hermes`, otherwise everything ends up under `/root`.

### 4. Copilot token (secret)

Studio uses the GitHub Copilot SDK. Create a **fine-grained personal access token**
(GitHub → Settings → Developer settings → Fine-grained tokens) with the account permission **"Copilot Requests"**
(read-only). The token goes only onto the volume, never into the image or into Compose files in Git:

```bash
docker exec -it -u hermes hermes sh -c 'umask 077; printf "Token: "; stty -echo; read -r t; stty echo; echo; printf "\nCARLEARN_COPILOT_TOKEN=%s\n" "$t" >> /opt/data/.env'
```

Alternatively, interactively: `docker exec -it -u hermes hermes hermes plugins config carlearn` → "GitHub-Copilot-Token".
The plugin passes the token exclusively as `COPILOT_GITHUB_TOKEN` to the Studio process and does not log
it.

### 5. Grant the card permission (optional, recommended)

For the completion card in the dashboard, the plugin needs the capability `conversation.cards`. Hermes only asks for it
interactively:

```bash
docker exec -it -u hermes hermes hermes plugins enable carlearn
```

Without the grant, everything works; only the additional card is omitted (the chat message still arrives).

### 6. Expose the dashboard with sign-in

The app talks to Hermes's dashboard API (port 9119). It must be protected with user/password:

```yaml
# docker-compose.yml (excerpt) – values in a .env next to the Compose file, not in Git
services:
  hermes:
    image: nousresearch/hermes-agent:latest
    command: gateway run
    environment:
      HERMES_DASHBOARD: "1"
      HERMES_DASHBOARD_BASIC_AUTH_USERNAME: ${HERMES_USER}
      HERMES_DASHBOARD_BASIC_AUTH_PASSWORD: ${HERMES_PASSWORD}
      HERMES_DASHBOARD_BASIC_AUTH_SECRET: ${HERMES_SESSION_SECRET}   # openssl rand -hex 32; keeps logins across restarts
    ports:
      - "127.0.0.1:9119:9119"   # local only; the app comes in via Tailscale (step 7)
    volumes:
      - hermes-data:/opt/data
```

With `docker run`, correspondingly `-e HERMES_DASHBOARD=1 -e HERMES_DASHBOARD_BASIC_AUTH_USERNAME=… -e …PASSWORD=…
-e …SECRET=… -p 127.0.0.1:9119:9119`. If you already use AllFather this way, nothing needs to change here.

Without an auth provider, Hermes refuses a non-loopback bind (the dashboard service exits with exit code 78).

### 7. HTTPS for the app (Tailscale)

The app only accepts HTTPS. The easiest way, on the Hermes Docker host:

```bash
sudo tailscale serve --bg --https=443 http://127.0.0.1:9119
tailscale serve status        # shows https://<host>.<tailnet>.ts.net
```

Then enter `https://<host>.<tailnet>.ts.net` in the app. The phone must be in the same tailnet. This works
the same at home and on the go. Plain LAN access via `http://` is deliberately not possible.

### 8. Restart

```bash
docker restart hermes          # or docker compose up -d
```

### 9. Verification

```bash
docker exec -u hermes hermes hermes plugins list | grep carlearn          # enabled
docker exec -u hermes hermes /opt/data/.local/share/uv/tools/learnontheroad-studio/bin/python \
  -c "import learnontheroad_studio.pipeline, sherpa_onnx; print('studio ok', sherpa_onnx.__version__)"   # version pinned in studio/uv.lock
python3 ~/LearnOnTheRoad/hermes-plugin/scripts/verify_hermes.py https://<host>.<tailnet>.ts.net "$HERMES_USER" "$HERMES_PASSWORD"
```

`verify_hermes.py` (Python standard library only) checks login, token refresh, 401 without a token, `/info` with
the signing key, the package list, the language prompt (`422 language_required`), the SSRF block and the protection against
path traversal. All lines must show `[OK ]`. The `info` line contains the `fingerprint` that the app displays.

A real test build (takes a few minutes; the first one additionally downloads the Piper voice, approx. 100 MB):

```bash
python3 ~/LearnOnTheRoad/hermes-plugin/scripts/verify_hermes.py https://<host>.<tailnet>.ts.net "$HERMES_USER" "$HERMES_PASSWORD" \
  --build https://learn.microsoft.com/de-de/training/modules/introduction-to-github-copilot/ de
```

After that, the package appears in the app under **Packages from Hermes**.

### Updating

Repeat steps 2, 3 and 8 (or the one-line release install and step 8). Token, signing key and packages are preserved on the volume.

### Uninstalling

```bash
docker exec -u hermes hermes hermes plugins disable carlearn
docker exec -u hermes hermes sh -c 'rm -rf /opt/data/plugins/carlearn /opt/data/carlearn-src; /opt/data/.local/bin/uv tool uninstall learnontheroad-studio'
# Packages and keys: /opt/data/plugin-data/carlearn (only delete if they are no longer needed)
```

### NAS as working directory (optional)

Learning packages, build working files, temp files, Piper voices (approx. 100 MB) and the Copilot draft cache can
live on a NAS share instead of the host's local storage. Configuration, job status, credentials and
signing keys always stay in the protected volume under `/opt/data/plugin-data/carlearn`.

1. **Mount the share on the Docker host** before Docker starts. The container user `hermes` has UID/GID 10000;
   the share must be writable for it. Examples for `/etc/fstab`:

   ```text
   # NFS (on the NAS: share for the Docker host IP, rw; owner 10000:10000 or squash to these IDs)
   nas.local:/volume1/carlearn  /mnt/nas/carlearn  nfs4  rw,hard,_netdev,nofail,x-systemd.automount  0 0
   # SMB/CIFS (credentials in /root/.smb-carlearn, chmod 600)
   //nas.local/carlearn  /mnt/nas/carlearn  cifs  credentials=/root/.smb-carlearn,uid=10000,gid=10000,file_mode=0660,dir_mode=0770,_netdev,nofail,x-systemd.automount  0 0
   ```

   File locking must work: do not use `nolock` with NFSv3 or `nobrl` with CIFS.

   **Important:** mount a dedicated, empty subfolder (`//nas.local/Multimedia/LearnOnTheRoad`,
   `nas.local:/volume1/Multimedia/LearnOnTheRoad`), never the root of a share with other data. Existing mounts need no rename. The plugin refuses
   a working directory with foreign content (e.g. `Filme`, `Serien`). Only `.carlearn-workdir`,
   `packages/`, `work/` and `studio-cache/` are allowed. Entries created automatically by the NAS (e.g. `@eaDir` from
   media indexing, `#recycle`, `.DS_Store`) also count as foreign: disable indexing and the recycle bin for this folder on the
   NAS, or remove such entries by hand.

2. **Create the marker file** (once, with the share mounted):

   ```bash
   sudo mount /mnt/nas/carlearn && sudo touch /mnt/nas/carlearn/.carlearn-workdir
   sudo chown 10000:10000 /mnt/nas/carlearn /mnt/nas/carlearn/.carlearn-workdir   # for NFS; for CIFS via uid/gid
   ```

   Without this file, the plugin rejects every job. This makes it obvious when the share is not mounted and
   Docker only sees the empty directory on local storage.

3. **Bind mount into the container** (Compose excerpt for step 6) and restart:

   ```yaml
       volumes:
         - hermes-data:/opt/data
         - /mnt/nas/carlearn:/mnt/carlearn
   ```

   With `docker run`, correspondingly `-v /mnt/nas/carlearn:/mnt/carlearn`. Then `docker compose up -d`.

4. **Set the setting**, restart and check:

   ```bash
   docker exec -u hermes hermes hermes config set plugins.entries.carlearn.settings.working_directory /mnt/carlearn
   docker restart hermes
   docker exec -u hermes hermes sh -c 'ls -la /mnt/carlearn/.carlearn-workdir && touch /mnt/carlearn/.probe && rm /mnt/carlearn/.probe && echo schreibbar'
   ```

On the share, `packages/` (finished, signed packages), `work/<job>/` (build files and `tmp/`
of the Studio process, deleted after every job) and `studio-cache/{voices,drafts}` are created. In the protected volume,
`studio-home/` is created with Studio's own key and references (symlinks) to these caches.

**Behavior on failure:** before every job, and again when the build starts, the plugin checks whether the
directory exists, contains the marker file, has no foreign content and is writable. Otherwise the job aborts with a
clear message ("Arbeitsverzeichnis … ist nicht verfügbar / nicht beschreibbar" – working directory … is not available / not writable, HTTP `503 workdir_unavailable`).
It never silently falls back to the host's local storage and creates nothing as long as the check fails. If the
share fails during a running build, that job fails with a file error; resend it once
the NAS is back. The package list and download then also return `503`, and `/info` shows the error under
`storage.error`.

**Switching:** only change the setting when no job is running, then restart Hermes. A job running during the
switch still writes to the old location. Existing packages are not moved or
deleted; after the switch they no longer appear in the list. If needed, copy them once by hand:
`docker exec -u hermes hermes cp -a /opt/data/plugin-data/carlearn/packages/. /mnt/carlearn/packages/`.
An empty value restores the previous behavior. The Copilot CLI runtime (`~/.cache`, `~/.copilot`)
stays in the volume; it is small.

## Configuration

`hermes plugins config carlearn` or `plugins.entries.carlearn.settings` in `/opt/data/config.yaml`:

| Key | Default | Meaning |
|---|---|---|
| `allowed_hosts` | `["learn.microsoft.com"]` | Allowed source hosts, `https` only. `.example.com` allows subdomains. IP addresses, ports and credentials in URLs are always blocked. The crawler currently supports only Microsoft Learn. |
| `model_backend` | `copilot-sdk` | `copilot-sdk`: Studio uses the Copilot SDK with the token. `hermes` is prepared but not usable yet (see ADR 005). |
| `copilot_token` | – | Secret, corresponds to `CARLEARN_COPILOT_TOKEN` in `/opt/data/.env`. |
| `studio_python` | empty | Interpreter with `learnontheroad_studio`. Empty = `~/.local/share/uv/tools/learnontheroad-studio/bin/python`, with legacy `carlearn-studio` fallback. |
| `working_directory` | empty | Absolute path in the container for large files, e.g. `/mnt/carlearn` (NAS). Must exist, contain `.carlearn-workdir` and be writable. Empty = everything under `/opt/data/plugin-data/carlearn`. See "NAS as working directory". |
| `quota_mb` | `2048` | Storage quota. The oldest packages are deleted when it is exceeded. |
| `max_package_mb` | `500` | Larger results are discarded. |
| `max_packages` | `50` | Maximum number of stored packages. |
| `max_concurrent_jobs` | `1` | Parallel builds (leave at 1 on low-power hosts). |
| `job_timeout_minutes` | `90` | Abort hanging builds. |
| `completion_card` | `true` | Additional card on completion. |
| `voice` | `default` | Narrator voice when a job does not choose one: `female`, `male` or `default` (original voice of the course language: de male Thorsten, en female Lessac). The tool argument `voice` of `carlearn_create_package` overrides it per job. |
| `extra_env` | `[]` | Names of further environment variables for the Studio process, e.g. `HTTPS_PROXY`. |

Data is stored under `/opt/data/plugin-data/carlearn/`: `packages/` (finished packages), `jobs/` (job status),
`keys/signing-ed25519.pem` (private signing key, readable only by `hermes`), `studio/` (Piper voices).
With `working_directory`, `packages/`, the build working directories and the Studio caches live there; `jobs/`,
`keys/` and `studio-home/` stay here.

## HTTP API for the app

All routes are behind the dashboard sign-in (`Authorization: Bearer <access_token>` or session cookie),
prefix `/api/plugins/carlearn`.

| Method and path | Purpose |
|---|---|
| `GET /info` | API version, languages, allowed hosts, storage, public signing key |
| `GET /signing-key` | Public Ed25519 key and fingerprint |
| `GET /packages` | Package list with title, language, duration, size, SHA-256 |
| `GET /packages/{id}` | A single package |
| `GET /packages/{id}/download` | `.clpkg`, header `X-Content-SHA256` |
| `DELETE /packages/{id}` | Delete a package |
| `GET /jobs`, `POST /jobs` | List jobs, start a new job `{"url","language","instructions"?,"voice"?}` (`422 language_required`, `400 url_rejected`, `400 instructions_invalid`, `400 voice_invalid`). `voice` is `female` or `male`; omitted = setting `voice`, else the default voice of the course language. `instructions` are optional **Authoring notes** ("Hinweise zur Erstellung") (≤ 2000 characters, no markup). The entered URL is passed unchanged to Studio and ends up as `originalUrl` in the manifest; jobs return `originalUrl` and `instructions` |
| `GET /jobs/{id}`, `DELETE /jobs/{id}` | Status, cancel |

If the configured working directory is unavailable, package and job routes respond with
`503 {"error":"workdir_unavailable","message":…}`.

Sign-in as with AllFather: `POST /auth/password-login`, then `POST /auth/native/refresh` with the refresh token
from the cookie `hermes_session_rt`. On `401`, the app renews the token; otherwise it signs in again.

## Troubleshooting

| Symptom | Cause and solution |
|---|---|
| App: "Hermes must be reachable via https" ("Hermes muss per https erreichbar sein") | The app only allows HTTPS. Set up Tailscale Serve (step 7). |
| App: "Hermes not reachable: …" ("Hermes nicht erreichbar: …") | Phone not in the tailnet, `tailscale serve` not active or container stopped. |
| App: "Wrong user name or password" ("Benutzername oder Passwort falsch") / "Hermes session expired" ("Hermes-Sitzung abgelaufen") | Check user/password. Set `HERMES_DASHBOARD_BASIC_AUTH_SECRET`, otherwise sessions expire on every restart. |
| App: "Too many sign-in attempts" ("Zu viele Anmeldeversuche") (429) | Hermes allows 10 login attempts per 60 s and IP. Wait a minute. |
| Dashboard not reachable, container log "exit 78" | Non-loopback bind without an auth provider. Set the Basic Auth variables (step 6). |
| App: plugin not found (404) | Plugin not enabled or container not restarted: `hermes plugins list`, step 8. |
| Build: Studio module is not installed | Run step 3 again (as `-u hermes`). If the path differs, set `studio_python`; new installs use `learnontheroad_studio`, existing installs may use `carlearn_studio`. |
| Build: "Copilot authentication failed: Not authenticated" | Token missing, invalid/expired or without "Copilot Requests". Step 4, then restart. |
| Build: "Time limit … exceeded" ("Zeitlimit … überschritten") | Large learning path on slow hardware. Increase `job_timeout_minutes` or send individual modules. |
| Hermes asks for the language | Intended: the URL has no locale. Answer "German" or "English", or use `/de-de/` URLs. |
| `url_rejected` | Host not in `allowed_hosts`, not `https`, IP address or URL with port/credentials. |
| No card in the dashboard | `conversation.cards` not granted (step 5) or `completion_card: false`. The chat message still arrives. |
| Downloads hang or arrive delayed | `plugins.isolation: host` buffers responses. Leave it at `in_process` (default). |
| App: "Signing key changed" ("Signaturschlüssel geändert") | Volume/key regenerated or a foreign server. Only trust it if you did it yourself; compare the fingerprint with `verify_hermes.py`. |
| "Working directory … is not available" ("Arbeitsverzeichnis … ist nicht verfügbar") / `workdir_unavailable` | NAS not mounted, bind mount missing or `.carlearn-workdir` missing. Check on the host with `findmnt /mnt/nas/carlearn`, then `docker restart hermes`. |
| "Working directory … contains foreign content (…)" ("Arbeitsverzeichnis … enthält fremde Inhalte (…)") | The share root is mounted instead of the dedicated LearnOnTheRoad subfolder, or other files are there. Correct the mount to the subfolder and create the marker file there; remove the `.carlearn-workdir` mistakenly created in the root and empty project folders by hand. |
| "Working directory … is not writable" ("Arbeitsverzeichnis … ist nicht beschreibbar") | Permissions: UID/GID 10000 needs write access (NFS squash, CIFS `uid=10000,gid=10000`), share not `ro`. |
| "… is a directory instead of a reference" ("… ist ein Verzeichnis statt eines Verweises") | `/opt/data/plugin-data/carlearn/studio-home/` contains a real `voices/` or `drafts/`. Move or delete it by hand; the plugin deletes nothing. |
| Script: "Locked constraints lack a sherpa-onnx pin." | `studio/uv.lock` or the release constraints file was modified. sherpa-onnx must stay pinned to the version Studio is tested with. |
| Release install: "... is not listed in SHA256SUMS.txt" or the bundle name lookup finds nothing | The selected release is not a `release-all` release (e.g. a standalone Android release became "latest"). Use the pinned command of a `release-all` release. |
| Release install: "Checksum mismatch for ..." | Download corrupted or the release assets changed. Do not bypass the check; retry, or report it if it persists. |
| Every `hermes` command warns "install out of sync (pnpm…)" | Harmless; concerns Hermes's web UI, not the plugin. |

Error details: the job's `error` field (`carlearn_job_status`, app list or `GET /api/plugins/carlearn/jobs/<id>`).
Tokens in it are redacted. Working directories are deleted after every job. Hermes itself: `docker logs hermes`.

## Development

```powershell
cd hermes-plugin; uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```

The tests use fakes for the Hermes plugin API and the Studio pipeline, without network. Notes for changes:
`.github/skills/hermes-plugin/SKILL.md`.
