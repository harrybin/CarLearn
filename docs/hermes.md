# CarLearn über Hermes

Mit dem Hermes-Plugin `carlearn` entstehen Lernpakete unterwegs: Du schickst deinem selbst gehosteten
[Hermes Agent](https://github.com/NousResearch/hermes-agent) eine Microsoft-Learn-URL. Hermes baut im Hintergrund ein
signiertes `.clpkg`, und die CarLearn-App lädt es direkt herunter. Im Auto steht es danach wie jedes andere Paket bereit.
Entscheidungen und Recherche: [ADR 005](adr/005-hermes-plugin.md).

```mermaid
flowchart LR
  U[Du, z. B. per AllFather] -- "URL + Sprache" --> H[Hermes-Agent]
  H -- carlearn_create_package --> P[Plugin carlearn]
  P -- Subprozess --> S[carlearn_studio<br/>Crawler · Copilot SDK · Piper · lameenc]
  S -- signiertes .clpkg --> V[(/opt/data/plugin-data/carlearn)]
  A[CarLearn-App] -- "HTTPS + Bearer<br/>/api/plugins/carlearn/*" --> H
  V --> A
```

| Baustein | Ort |
|---|---|
| Plugin (Tools, Skill, Dashboard-API) | `hermes-plugin/carlearn/` |
| Installationsskript für den Container | `hermes-plugin/scripts/install-in-container.sh` |
| Prüfskript für die Installation | `hermes-plugin/scripts/verify_hermes.py` |
| App-Client | `core/hermes/`, UI in `feature/library/HermesScreen.kt` |

Externe Dienste: Nur GitHub Copilot über das Copilot SDK. Crawler, Sprachsynthese (sherpa-onnx + Piper), MP3 (lameenc)
und Signatur (Ed25519) laufen lokal im Hermes-Container.

## Bedienung

### Per Chat: „Schick Hermes die URL“

> Mach mir ein CarLearn-Paket aus https://learn.microsoft.com/de-de/training/paths/copilot/

- **Sprache:** Deutsch (`de`) oder Englisch (`en`). Enthält die URL ein Locale wie `/de-de/` oder `/en-us/`, wird es
  übernommen. Fehlt es und nennst du keine Sprache, **fragt Hermes nach**, bevor es baut. Das Tool lehnt Aufträge ohne
  Sprache mit `language_required` ab, das Modell fragt dann zurück.
- **Quelle:** Standardmäßig nur `learn.microsoft.com` (Kurse, Lernpfade, Module).
- **Dauer:** Ein Build dauert je nach Umfang mehrere Minuten. Hermes meldet den Fortschritt auf Nachfrage
  („Wie weit ist das CarLearn-Paket?“ → `carlearn_job_status`). Am Ende kommt eine Nachricht mit Titel, Dauer und dem
  Hinweis **„in CarLearn verfügbar“**, im Dashboard zusätzlich eine Karte.
- **Weitere Befehle:** „Welche CarLearn-Pakete gibt es?“ (`carlearn_list_packages`), „Lösch das AZ-900-Paket“
  (`carlearn_delete_package`).

### In der App

1. Bibliothek → Wolken-Symbol **„Pakete von Hermes“**.
2. **Mit Hermes verbinden:** Adresse (z. B. `https://pi.tailnet-name.ts.net`), Benutzer und Passwort des
   Hermes-Dashboards. Das Passwort wird nicht gespeichert, nur die Tokens (verschlüsselt, Android Keystore).
3. Beim ersten Verbinden merkt sich die App den **Signaturschlüssel** von Hermes (Trust on First Use). Die ersten
   16 Zeichen des Fingerabdrucks stehen unter „Schlüssel:“. Vergleiche sie einmal mit dem Wert aus
   `verify_hermes.py` (Abschnitt Verifikation).
4. **Laden** lädt ein Paket, prüft SHA-256 und Ed25519-Signatur gegen den gemerkten Schlüssel und importiert es über
   den normalen, strikt validierenden `.clpkg`-Import.
5. **Neues Lernpaket:** URL eingeben, Sprache wählen (wird aus der URL vorbelegt), „Auf Hermes erstellen“. Der Fortschritt
   erscheint in der Liste.

Ändert sich der Schlüssel (z. B. Volume neu angelegt), warnt die App mit „Signaturschlüssel geändert“. Vertraue dem
neuen Schlüssel nur, wenn du die Änderung selbst verursacht hast.

## Installation im Hermes-Docker (z. B. Raspberry Pi)

Diese Anleitung ist eigenständig. Getestet mit `nousresearch/hermes-agent:latest` (v0.23.6) und Hermes-Datenvolume
unter `/opt/data`. Funktioniert auf `arm64` (Raspberry Pi 4/5, 64-bit OS) und `amd64`.

Platzhalter: `hermes` = Name des Containers (`docker ps`), `~/CarLearn` = Checkout auf dem Host.

### 1. Voraussetzungen

- Hermes läuft als Container mit persistentem Volume auf `/opt/data`.
- Auf dem Host: `git`, Docker, für HTTPS-Zugriff der App [Tailscale](https://tailscale.com/) (empfohlen).
- Etwa 1,5 GB frei auf dem Volume (Python 3.12, Studio-Abhängigkeiten, Copilot-Runtime, Piper-Stimmen, Pakete).
- Ein GitHub-Konto mit Copilot-Lizenz.

### 2. Quellen in den Container kopieren

```bash
git clone https://github.com/harrybin/CarLearn.git ~/CarLearn   # oder: cd ~/CarLearn && git pull
cd ~/CarLearn
git checkout harrybin-hermes-plugin                              # bis der Branch gemergt ist
docker exec -u root hermes rm -rf /opt/data/carlearn-src
docker exec -u root hermes mkdir -p /opt/data/carlearn-src
docker cp hermes-plugin hermes:/opt/data/carlearn-src/hermes-plugin
docker cp studio        hermes:/opt/data/carlearn-src/studio
docker exec -u root hermes chown -R hermes:hermes /opt/data/carlearn-src
```

### 3. Plugin und Studio installieren

```bash
docker exec -u hermes hermes sh /opt/data/carlearn-src/hermes-plugin/scripts/install-in-container.sh
```

Das Skript arbeitet idempotent und schreibt nur auf das Volume (überlebt Image-Updates):

- installiert `uv` (fest gepinnt, SHA-256-geprüft) nach `/opt/data/.local/bin`,
- installiert `carlearn_studio` als uv-Tool mit eigenem Python 3.12 und den Versionen aus `studio/uv.lock`
  (u. a. **sherpa-onnx 1.12.40** – 2.x entfernt das Piper-Frontend, das Skript bricht sonst ab),
- lädt die GitHub-Copilot-Runtime für das Copilot SDK vorab,
- kopiert das Plugin nach `/opt/data/plugins/carlearn` und aktiviert es (`hermes plugins enable carlearn`).

Wichtig: immer `-u hermes` verwenden, sonst landet alles unter `/root`.

### 4. Copilot-Token (Secret)

Das Studio nutzt das GitHub Copilot SDK. Lege ein **Fine-grained Personal Access Token** an
(GitHub → Settings → Developer settings → Fine-grained tokens) mit der Kontoberechtigung **„Copilot Requests“**
(Read-only). Das Token kommt nur auf das Volume, nie ins Image oder in Compose-Dateien im Git:

```bash
docker exec -it -u hermes hermes sh -c 'umask 077; printf "Token: "; stty -echo; read -r t; stty echo; echo; printf "\nCARLEARN_COPILOT_TOKEN=%s\n" "$t" >> /opt/data/.env'
```

Alternativ interaktiv: `docker exec -it -u hermes hermes hermes plugins config carlearn` → „GitHub-Copilot-Token“.
Das Plugin reicht das Token ausschließlich als `COPILOT_GITHUB_TOKEN` an den Studio-Prozess weiter und protokolliert
es nicht.

### 5. Karten-Berechtigung erteilen (optional, empfohlen)

Für die Fertig-Karte im Dashboard braucht das Plugin die Fähigkeit `conversation.cards`. Hermes fragt sie nur
interaktiv ab:

```bash
docker exec -it -u hermes hermes hermes plugins enable carlearn
```

Ohne Freigabe funktioniert alles, nur die zusätzliche Karte entfällt (die Chat-Nachricht kommt trotzdem).

### 6. Dashboard mit Anmeldung freigeben

Die App spricht mit der Dashboard-API von Hermes (Port 9119). Diese muss mit Benutzer/Passwort geschützt sein:

```yaml
# docker-compose.yml (Ausschnitt) – Werte in einer .env neben der Compose-Datei, nicht im Git
services:
  hermes:
    image: nousresearch/hermes-agent:latest
    command: gateway run
    environment:
      HERMES_DASHBOARD: "1"
      HERMES_DASHBOARD_BASIC_AUTH_USERNAME: ${HERMES_USER}
      HERMES_DASHBOARD_BASIC_AUTH_PASSWORD: ${HERMES_PASSWORD}
      HERMES_DASHBOARD_BASIC_AUTH_SECRET: ${HERMES_SESSION_SECRET}   # openssl rand -hex 32; hält Logins über Neustarts
    ports:
      - "127.0.0.1:9119:9119"   # nur lokal; die App kommt über Tailscale (Schritt 7)
    volumes:
      - hermes-data:/opt/data
```

Mit `docker run` entsprechend `-e HERMES_DASHBOARD=1 -e HERMES_DASHBOARD_BASIC_AUTH_USERNAME=… -e …PASSWORD=…
-e …SECRET=… -p 127.0.0.1:9119:9119`. Wer AllFather schon so nutzt, muss hier nichts ändern.

Ohne Auth-Provider verweigert Hermes einen Nicht-Loopback-Bind (Dashboard-Dienst endet mit Exit-Code 78).

### 7. HTTPS für die App (Tailscale)

Die App akzeptiert nur HTTPS. Am einfachsten auf dem Pi-Host:

```bash
sudo tailscale serve --bg --https=443 http://127.0.0.1:9119
tailscale serve status        # zeigt https://<pi>.<tailnet>.ts.net
```

In der App dann `https://<pi>.<tailnet>.ts.net` eintragen. Das Handy muss im selben Tailnet sein. Das funktioniert
zu Hause und unterwegs gleich. Ein reiner LAN-Zugriff per `http://` ist absichtlich nicht möglich.

### 8. Neustart

```bash
docker restart hermes          # bzw. docker compose up -d
```

### 9. Verifikation

```bash
docker exec -u hermes hermes hermes plugins list | grep carlearn          # enabled
docker exec -u hermes hermes /opt/data/.local/share/uv/tools/carlearn-studio/bin/python \
  -c "import carlearn_studio.pipeline, sherpa_onnx; print('studio ok', sherpa_onnx.__version__)"   # 1.12.40
python3 ~/CarLearn/hermes-plugin/scripts/verify_hermes.py https://<pi>.<tailnet>.ts.net "$HERMES_USER" "$HERMES_PASSWORD"
```

`verify_hermes.py` (nur Python-Standardbibliothek) prüft Login, Token-Refresh, 401 ohne Token, `/info` mit
Signaturschlüssel, Paketliste, die Sprach-Nachfrage (`422 language_required`), die SSRF-Sperre und den Schutz gegen
Pfad-Traversal. Alle Zeilen müssen `[OK ]` zeigen. Die Zeile `info` enthält den `fingerprint`, den die App anzeigt.

Ein echter Test-Build (dauert einige Minuten, der erste lädt zusätzlich die Piper-Stimme, ca. 100 MB):

```bash
python3 ~/CarLearn/hermes-plugin/scripts/verify_hermes.py https://<pi>.<tailnet>.ts.net "$HERMES_USER" "$HERMES_PASSWORD" \
  --build https://learn.microsoft.com/de-de/training/modules/introduction-to-github-copilot/ de
```

Danach erscheint das Paket in der App unter „Pakete von Hermes“.

### Aktualisieren

Schritte 2, 3 und 8 wiederholen. Token, Signaturschlüssel und Pakete bleiben auf dem Volume erhalten.

### Deinstallieren

```bash
docker exec -u hermes hermes hermes plugins disable carlearn
docker exec -u hermes hermes sh -c 'rm -rf /opt/data/plugins/carlearn /opt/data/carlearn-src; /opt/data/.local/bin/uv tool uninstall carlearn-studio'
# Pakete und Schlüssel: /opt/data/plugin-data/carlearn (nur löschen, wenn sie nicht mehr gebraucht werden)
```

### NAS als Arbeitsverzeichnis (optional)

Lernpakete, Build-Arbeitsdateien, Temp-Dateien, Piper-Stimmen (ca. 100 MB) und der Copilot-Entwurfscache können
auf einer NAS-Freigabe statt auf der SD-Karte/SSD des Pi liegen. Konfiguration, Auftragsstatus, Zugangsdaten und
Signaturschlüssel bleiben immer im geschützten Volume unter `/opt/data/plugin-data/carlearn`.

1. **Freigabe auf dem Pi-Host einhängen**, bevor Docker startet. Der Container-Benutzer `hermes` hat UID/GID 10000,
   die Freigabe muss für ihn schreibbar sein. Beispiele für `/etc/fstab`:

   ```text
   # NFS (auf dem NAS: Freigabe für die Pi-IP, rw; Besitzer 10000:10000 oder squash auf diese IDs)
   nas.local:/volume1/carlearn  /mnt/nas/carlearn  nfs4  rw,hard,_netdev,nofail,x-systemd.automount  0 0
   # SMB/CIFS (Zugangsdaten in /root/.smb-carlearn, chmod 600)
   //nas.local/carlearn  /mnt/nas/carlearn  cifs  credentials=/root/.smb-carlearn,uid=10000,gid=10000,file_mode=0660,dir_mode=0770,_netdev,nofail,x-systemd.automount  0 0
   ```

   Dateisperren müssen funktionieren: bei NFSv3 nicht `nolock`, bei CIFS nicht `nobrl` verwenden.

   **Wichtig:** Einen eigenen, leeren Unterordner einhängen (`//nas.local/Multimedia/CarLearn`,
   `nas.local:/volume1/Multimedia/CarLearn`), nie die Wurzel einer Freigabe mit anderen Daten. Das Plugin verweigert
   ein Arbeitsverzeichnis mit fremden Inhalten (z. B. `Filme`, `Serien`). Erlaubt sind ausschließlich `.carlearn-workdir`,
   `packages/`, `work/` und `studio-cache/`. Auch automatisch angelegte NAS-Einträge (z. B. `@eaDir` durch die
   Medienindizierung, `#recycle`, `.DS_Store`) gelten als fremd: Indizierung und Papierkorb für diesen Ordner auf dem
   NAS abschalten bzw. solche Einträge von Hand entfernen.

2. **Markierungsdatei anlegen** (einmalig, bei eingehängter Freigabe):

   ```bash
   sudo mount /mnt/nas/carlearn && sudo touch /mnt/nas/carlearn/.carlearn-workdir
   sudo chown 10000:10000 /mnt/nas/carlearn /mnt/nas/carlearn/.carlearn-workdir   # bei NFS; bei CIFS über uid/gid
   ```

   Ohne diese Datei lehnt das Plugin jeden Auftrag ab. So fällt auf, wenn die Freigabe nicht eingehängt ist und
   Docker nur das leere Verzeichnis auf der SD-Karte sieht.

3. **Bind-Mount in den Container** (Compose-Ausschnitt zu Schritt 6) und Neustart:

   ```yaml
       volumes:
         - hermes-data:/opt/data
         - /mnt/nas/carlearn:/mnt/carlearn
   ```

   Mit `docker run` entsprechend `-v /mnt/nas/carlearn:/mnt/carlearn`. Danach `docker compose up -d`.

4. **Einstellung setzen**, Neustart und prüfen:

   ```bash
   docker exec -u hermes hermes hermes config set plugins.entries.carlearn.settings.working_directory /mnt/carlearn
   docker restart hermes
   docker exec -u hermes hermes sh -c 'ls -la /mnt/carlearn/.carlearn-workdir && touch /mnt/carlearn/.probe && rm /mnt/carlearn/.probe && echo schreibbar'
   ```

Auf der Freigabe entstehen `packages/` (fertige, signierte Pakete), `work/<auftrag>/` (Build-Dateien und `tmp/`
des Studio-Prozesses, nach jedem Auftrag gelöscht) und `studio-cache/{voices,drafts}`. Im geschützten Volume
entsteht `studio-home/` mit Studios eigenem Schlüssel und Verweisen (Symlinks) auf diese Caches.

**Verhalten bei Ausfall:** Das Plugin prüft vor jedem Auftrag und nochmals beim Start des Builds, ob das
Verzeichnis existiert, die Markierungsdatei enthält, keine fremden Inhalte hat und beschreibbar ist. Andernfalls bricht der Auftrag mit einer
klaren Meldung ab („Arbeitsverzeichnis … ist nicht verfügbar / nicht beschreibbar“, HTTP `503 workdir_unavailable`).
Es wird nie still auf den Pi-Speicher ausgewichen und nichts angelegt, solange die Prüfung fehlschlägt. Fällt die
Freigabe während eines laufenden Builds aus, scheitert dieser Auftrag mit einem Dateifehler; erneut senden, sobald
die NAS wieder da ist. Paketliste und Download liefern dann ebenfalls `503`, `/info` zeigt den Fehler unter
`storage.error`.

**Umstellen:** Die Einstellung nur ändern, wenn kein Auftrag läuft, danach Hermes neu starten. Ein bei der
Umstellung laufender Auftrag schreibt noch in den alten Ort. Vorhandene Pakete werden nicht verschoben oder
gelöscht; sie sind nach der Umstellung nicht mehr in der Liste. Bei Bedarf einmalig von Hand kopieren:
`docker exec -u hermes hermes cp -a /opt/data/plugin-data/carlearn/packages/. /mnt/carlearn/packages/`.
Ein leerer Wert stellt das bisherige Verhalten wieder her. Die Copilot-CLI-Laufzeit (`~/.cache`, `~/.copilot`)
bleibt im Volume; sie ist klein.

## Konfiguration

`hermes plugins config carlearn` oder `plugins.entries.carlearn.settings` in `/opt/data/config.yaml`:

| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `allowed_hosts` | `["learn.microsoft.com"]` | Erlaubte Quell-Hosts, nur `https`. `.example.com` erlaubt Subdomains. IP-Adressen, Ports und Zugangsdaten in URLs sind immer gesperrt. Der Crawler unterstützt derzeit nur Microsoft Learn. |
| `model_backend` | `copilot-sdk` | `copilot-sdk`: Studio nutzt das Copilot SDK mit dem Token. `hermes` ist vorbereitet, aber noch nicht nutzbar (siehe ADR 005). |
| `copilot_token` | – | Secret, entspricht `CARLEARN_COPILOT_TOKEN` in `/opt/data/.env`. |
| `studio_python` | leer | Interpreter mit `carlearn_studio`. Leer = `~/.local/share/uv/tools/carlearn-studio/bin/python`. |
| `working_directory` | leer | Absoluter Pfad im Container für große Dateien, z. B. `/mnt/carlearn` (NAS). Muss existieren, `.carlearn-workdir` enthalten und beschreibbar sein. Leer = alles unter `/opt/data/plugin-data/carlearn`. Siehe „NAS als Arbeitsverzeichnis“. |
| `quota_mb` | `2048` | Speicherkontingent. Älteste Pakete werden bei Überschreitung gelöscht. |
| `max_package_mb` | `500` | Größere Ergebnisse werden verworfen. |
| `max_packages` | `50` | Höchstzahl gespeicherter Pakete. |
| `max_concurrent_jobs` | `1` | Parallele Builds (auf dem Pi bei 1 lassen). |
| `job_timeout_minutes` | `90` | Abbruch hängender Builds. |
| `completion_card` | `true` | Zusätzliche Karte bei Fertigstellung. |
| `extra_env` | `[]` | Namen weiterer Umgebungsvariablen für den Studio-Prozess, z. B. `HTTPS_PROXY`. |

Daten liegen unter `/opt/data/plugin-data/carlearn/`: `packages/` (fertige Pakete), `jobs/` (Auftragsstatus),
`keys/signing-ed25519.pem` (privater Signaturschlüssel, nur für `hermes` lesbar), `studio/` (Piper-Stimmen).
Mit `working_directory` liegen `packages/`, die Build-Arbeitsverzeichnisse und die Studio-Caches dort; `jobs/`,
`keys/` und `studio-home/` bleiben hier.

## HTTP-API für die App

Alle Routen liegen hinter der Dashboard-Anmeldung (`Authorization: Bearer <access_token>` oder Session-Cookie),
Präfix `/api/plugins/carlearn`.

| Methode und Pfad | Zweck |
|---|---|
| `GET /info` | API-Version, Sprachen, erlaubte Hosts, Speicher, öffentlicher Signaturschlüssel |
| `GET /signing-key` | Öffentlicher Ed25519-Schlüssel und Fingerabdruck |
| `GET /packages` | Paketliste mit Titel, Sprache, Dauer, Größe, SHA-256 |
| `GET /packages/{id}` | Ein Paket |
| `GET /packages/{id}/download` | `.clpkg`, Header `X-Content-SHA256` |
| `DELETE /packages/{id}` | Paket löschen |
| `GET /jobs`, `POST /jobs` | Aufträge auflisten, neuen Auftrag `{"url","language","instructions"?}` starten (`422 language_required`, `400 url_rejected`, `400 instructions_invalid`). `instructions` sind optionale „Hinweise zur Erstellung“ (≤ 2000 Zeichen, kein Markup). Die eingegebene URL geht unverändert an Studio und landet als `originalUrl` im Manifest; Jobs liefern `originalUrl` und `instructions` zurück |
| `GET /jobs/{id}`, `DELETE /jobs/{id}` | Status, Abbrechen |

Ist das konfigurierte Arbeitsverzeichnis nicht verfügbar, antworten Paket- und Auftragsrouten mit
`503 {"error":"workdir_unavailable","message":…}`.

Anmeldung wie bei AllFather: `POST /auth/password-login`, danach `POST /auth/native/refresh` mit dem Refresh-Token
aus dem Cookie `hermes_session_rt`. Bei `401` erneuert die App das Token, sonst meldet sie sich neu an.

## Fehlerbehebung

| Symptom | Ursache und Lösung |
|---|---|
| App: „Hermes muss per https erreichbar sein“ | Die App erlaubt nur HTTPS. Tailscale Serve einrichten (Schritt 7). |
| App: „Hermes nicht erreichbar: …“ | Handy nicht im Tailnet, `tailscale serve` nicht aktiv oder Container gestoppt. |
| App: „Benutzername oder Passwort falsch“ / „Hermes-Sitzung abgelaufen“ | Benutzer/Passwort prüfen. `HERMES_DASHBOARD_BASIC_AUTH_SECRET` setzen, sonst verfallen Sessions bei jedem Neustart. |
| App: „Zu viele Anmeldeversuche“ (429) | Hermes erlaubt 10 Login-Versuche pro 60 s und IP. Eine Minute warten. |
| Dashboard nicht erreichbar, Container-Log „exit 78“ | Nicht-Loopback-Bind ohne Auth-Provider. Basic-Auth-Variablen setzen (Schritt 6). |
| App: „Nicht gefunden – ist das CarLearn-Plugin in Hermes aktiv?“ (404) | Plugin nicht aktiviert oder Container nicht neu gestartet: `hermes plugins list`, Schritt 8. |
| Build: „carlearn_studio ist nicht installiert“ | Schritt 3 erneut ausführen (als `-u hermes`). Bei abweichendem Pfad `studio_python` setzen. |
| Build: „Copilot authentication failed: Not authenticated“ | Token fehlt oder ist ungültig/abgelaufen bzw. ohne „Copilot Requests“. Schritt 4, dann Neustart. |
| Build: „Zeitlimit … überschritten“ | Großer Lernpfad auf langsamer Hardware. `job_timeout_minutes` erhöhen oder einzelne Module schicken. |
| Hermes fragt nach der Sprache | Gewollt: Die URL hat kein Locale. Antworte „Deutsch“ oder „Englisch“, oder nutze `/de-de/`-URLs. |
| `url_rejected` | Host nicht in `allowed_hosts`, kein `https`, IP-Adresse oder URL mit Port/Zugangsdaten. |
| Keine Karte im Dashboard | `conversation.cards` nicht freigegeben (Schritt 5) oder `completion_card: false`. Die Chat-Nachricht kommt trotzdem. |
| Downloads hängen oder kommen verzögert | `plugins.isolation: host` puffert Antworten. Auf `in_process` (Standard) lassen. |
| App: „Signaturschlüssel geändert“ | Volume/Schlüssel neu erzeugt oder ein fremder Server. Nur vertrauen, wenn du es selbst warst; Fingerabdruck mit `verify_hermes.py` vergleichen. |
| „Arbeitsverzeichnis … ist nicht verfügbar“ / `workdir_unavailable` | NAS nicht eingehängt, Bind-Mount fehlt oder `.carlearn-workdir` fehlt. Auf dem Host mit `findmnt /mnt/nas/carlearn` prüfen, dann `docker restart hermes`. |
| „Arbeitsverzeichnis … enthält fremde Inhalte (…)“ | Die Freigabe-Wurzel statt des CarLearn-Unterordners ist eingehängt, oder dort liegen andere Dateien. Mount auf den Unterordner korrigieren, Markierungsdatei dort anlegen; die irrtümlich in der Wurzel angelegte `.carlearn-workdir` und leere CarLearn-Ordner von Hand entfernen. |
| „Arbeitsverzeichnis … ist nicht beschreibbar“ | Rechte: UID/GID 10000 braucht Schreibrecht (NFS-Squash, CIFS `uid=10000,gid=10000`), Freigabe nicht `ro`. |
| „… ist ein Verzeichnis statt eines Verweises“ | In `/opt/data/plugin-data/carlearn/studio-home/` liegt ein echtes `voices/` oder `drafts/`. Von Hand verschieben oder löschen; das Plugin löscht nichts. |
| Skript: „sherpa-onnx muss 1.12.40 sein“ | `studio/uv.lock` wurde verändert. sherpa-onnx muss 1.12.40 bleiben. |
| Jeder `hermes`-Befehl warnt „install out of sync (pnpm…)“ | Harmlos, betrifft die Web-UI von Hermes, nicht das Plugin. |

Fehlerdetails: Feld `error` des Auftrags (`carlearn_job_status`, App-Liste oder `GET /api/plugins/carlearn/jobs/<id>`).
Tokens darin werden geschwärzt. Arbeitsverzeichnisse werden nach jedem Auftrag gelöscht. Hermes selbst: `docker logs hermes`.

## Entwicklung

```powershell
cd hermes-plugin; uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```

Die Tests nutzen Fakes für die Hermes-Plugin-API und die Studio-Pipeline, ohne Netzwerk. Hinweise für Änderungen:
`.github/skills/hermes-plugin/SKILL.md`.
