# ADR 005 – Lernpakete über ein Hermes-Agent-Plugin erzeugen und ausliefern

- Status: Akzeptiert
- Datum: 2026-12-07

## Kontext

Der Nutzer betreibt [Hermes Agent](https://github.com/NousResearch/hermes-agent) selbst (Docker auf einem Raspberry Pi, ARM64) und spricht unterwegs mit ihm (z. B. über die App AllFather). Er möchte Hermes eine Microsoft-Learn-URL schicken. Hermes soll daraus ein `.clpkg` erzeugen, das die CarLearn-App direkt herunterlädt. Es gelten weiter ADR 002 (keine fremden Server-Dienste außer dem KI-Modell über GitHub Copilot) und ADR 004 (TTS und MP3 im eigenen Code). Hermes läuft beim Nutzer und ist ausdrücklich gewünscht. Es gilt deshalb nicht als fremder Dienst.

## Recherche (Hermes-Quellcode, `NousResearch/hermes-agent`)

| Frage | Ergebnis |
|---|---|
| Tools | `register(ctx)` in `__init__.py`; `ctx.register_tool(name, toolset, schema, handler, …)`. Handler sind synchron und laufen im Agent-Thread. |
| Hintergrundjobs | Keine Job-API. Plugins starten eigene Threads. Rückmeldungen gibt es per `ctx.post_message(text)` (nur innerhalb eines Handler-Threads, an die aktuelle Unterhaltung gebunden) oder per `ctx.post_card(...)` (Capability `conversation.cards`). |
| Skills | `ctx.register_skill(...)` bzw. ein Ordner `skills/<name>/SKILL.md` im Plugin. |
| Modell-Anfragen | `ctx.llm.complete_structured(...)` über die Hilfsaufgabe `auxiliary.<task>`. Der Provider ist konfigurierbar (`copilot`, `copilot-acp`). |
| Eigene HTTP-Routen | Ja. `dashboard/manifest.json` mit `api: plugin_api.py` exportiert einen FastAPI-`router`, eingehängt unter `/api/plugins/<name>/`. Die Routen liegen **hinter dem Auth-Gate des Dashboards** (gated mode, sobald nicht an Loopback gebunden wird). |
| Auth für native Clients | Gated REST akzeptiert `Authorization: Bearer <access token>` aus `POST /auth/password-login` (Cookies) und `POST /auth/native/refresh`. AllFather nutzt denselben Weg. |
| Datenablage | `plugins.plugin_storage.plugin_data_dir(name)` unter `$HERMES_HOME`, also im Docker-Volume `/opt/data`. Optional legt `working_directory` große Dateien (Pakete, Build-Dateien, Caches) auf ein NAS; Schlüssel und Auftragsstatus bleiben im Volume. Ein nicht verfügbares Verzeichnis führt zu `503 workdir_unavailable`, nie zu einem stillen Ausweichen. |
| Isolation | `plugins.isolation: host` puffert Antworten (60-s-Limit). Für Downloads mehrerer hundert MB braucht das Plugin `in_process`. |
| Installation im Docker | Plugin-Ordner nach `/opt/data/plugins/<name>/`, dann `hermes plugins enable <name>`. Das Image ist versiegelt (eigene Python-3.14-venv ohne pip), läuft als UID 10000 und verwendet `HOME=/opt/data`. |

## Entscheidung

1. **Plugin `carlearn`** (`hermes-plugin/`):
   - Tools `carlearn_create_package`, `carlearn_job_status`, `carlearn_list_packages` und `carlearn_delete_package`.
   - Ein Skill, der dem Modell die Sprachrückfrage vorschreibt.
   - Builds laufen in einem Hintergrund-Thread. Fortschritt und Abschluss meldet das Plugin per `post_message` bzw. `post_card`.
2. **Pipeline bleibt CarLearn Studio.** Das Plugin enthält keine eigene Pipeline-Logik. Es startet `carlearn_studio.pipeline.build_package` als **Subprozess** in einer eigenen uv-venv mit Python 3.12 auf dem Volume. Die Hermes-venv ist versiegelt und nutzt Python 3.14; sherpa-onnx ist auf 1.12.40 gepinnt, lameenc liefert ARM64-Wheels. Der Subprozess erhält nur eine minimale Umgebung und nicht alle Hermes-Secrets. Das Protokoll ist JSON-Lines über stdout/stdin (`core/runner.py`).
3. **Signatur:** Das Plugin signiert jedes Paket neu mit einem eigenen Ed25519-Schlüssel (`keys/signing-ed25519.pem` im Plugin-Datenordner). Die App pinnt dessen Fingerprint beim ersten Verbinden (TOFU) und prüft jedes Paket vor dem Import. Ändert sich der Schlüssel, warnt die App und fragt nach.
4. **Auslieferung:** Authentifizierte Dashboard-Routen unter `/api/plugins/carlearn/`:
   - `info`, `signing-key`;
   - `packages`, `packages/{id}`, `packages/{id}/download` (Stream, Header `X-Content-SHA256`);
   - `jobs` (GET/POST), `jobs/{id}` (GET/DELETE).

   Die App meldet sich wie AllFather an: Passwort-Login, danach Bearer und Native Refresh. Tokens und Passwort liegen AES-GCM-verschlüsselt mit einem Android-Keystore-Schlüssel. Es gibt keinen eigenen Port und keinen zweiten Login-Mechanismus.
5. **Transport:** Die App erlaubt nur HTTPS. Klartext ist app-weit gesperrt. Empfohlen ist `tailscale serve` vor dem Dashboard. Das funktioniert unterwegs und im LAN, sofern Tailscale auf dem Handy aktiv ist.
6. **KI-Modell, konfigurierbar über `model_backend`:**
   - `copilot-sdk` (Standard): Studio nutzt das GitHub Copilot SDK. Das SDK lädt die passende Copilot-CLI-Runtime (`linux-arm64`) von den GitHub-Releases, prüft die SHA-256 und legt sie unter `/opt/data/.cache` ab. Das Token ist das Hermes-Secret `CARLEARN_COPILOT_TOKEN` und gehört **nicht** ins Image. Das Plugin reicht es als `COPILOT_GITHUB_TOKEN` nur an den Studio-Prozess weiter.
   - `hermes`: Studio stellt Modell-Anfragen über eine stdin/stdout-Bridge an `ctx.llm`. Das Plugin verwirft jede Antwort, deren Provider nicht `copilot`/`copilot-acp` ist. **Offen:** `build_package` hat noch keinen `llm=`-Parameter. Bis Studio ihn anbietet, meldet der Runner eine klare Fehlermeldung.
7. **Sicherheit:**
   - Quell-Allowlist mit Standard `learn.microsoft.com`: nur https, Port 443, keine Credentials, keine IP-Literale. Das schützt gegen SSRF.
   - Paket-IDs sind 32 Hex-Zeichen, das verhindert Pfad-Traversal.
   - Größen-, Anzahl- und Quota-Limits; die ältesten Pakete werden zuerst gelöscht.
   - Zeitlimit pro Build.
   - Tokens werden in Logs und Fehlermeldungen maskiert.

## Alternativen

| Option | Warum nicht |
|---|---|
| Eigener HTTP-Server im Plugin (zweiter Port) | Eigene Auth nötig, zusätzlich exponierter Port, umgeht das Auth-Gate von Hermes |
| Pakete per Messenger/Datei-Anhang schicken | Größenlimits; ein `.clpkg` gelangt nicht in den sicheren Import der App |
| Pipeline in die Hermes-venv installieren | Die venv ist versiegelt (Python 3.14, kein pip); sherpa-onnx 1.12.40 hat dafür keine Wheels |
| Copilot CLI per npm ins Image | Das Image ist schreibgeschützt; das SDK bringt einen geprüften Runtime-Download mit |

## Konsequenzen

- Das Dashboard muss mit Auth-Provider (Basic Auth) auf einer Nicht-Loopback-Adresse laufen. Die App erreicht es nur über HTTPS (Tailscale).
- Neue Hermes-Versionen können die Plugin-API ändern. Die Hermes-Aufrufe sind deshalb in `carlearn/__init__.py` und `dashboard/plugin_api.py` gekapselt. Der Kern (`carlearn/core`) ist Hermes-frei und vollständig getestet.
- Der erste Build dauert länger: Er lädt Copilot-Runtime und Piper-Stimme (je ca. 100 MB) auf das Volume.
