# CarLearn Studio - Windows-PC-App

Die PC-App erzeugt aus Microsoft Learn signierte Hörkurse mit MP3, Visuals und
Zeitmarken. Die React-Oberfläche nutzt die bestehende Python-Pipeline direkt;
TTS und MP3 laufen auf dem PC. Nur die Texterstellung nutzt GitHub Copilot.
Die Entscheidung steht in [ADR 005](adr/005-windows-desktop.md).

## Installation: portables ZIP

1. Im GitHub-Actions-Lauf **desktop-ci** das Artefakt
   **CarLearn-Studio-windows-x64** herunterladen und vollständig entpacken.
2. Windows 10/11 x64 mit Microsoft Edge **WebView2 Evergreen Runtime** verwenden.
   Auf Windows 11 ist diese normalerweise vorhanden; andernfalls die Runtime von
   Microsoft installieren. Nicht nur die EXE aus dem Ordner kopieren.
3. `CarLearn-Studio.exe` im entpackten Ordner starten. EXE, Fenster und
   Taskleiste zeigen das CarLearn-Icon (Lenkrad mit blauer Audiowelle,
   `desktop/assets/carlearn.ico` aus `docs/design/carlearn.ico`). Python und Node sind für
   die portable App nicht erforderlich. Der Build ist derzeit **nicht signiert**.
   Sicherheitswarnungen nicht automatisiert umgehen; für eine reguläre Verteilung
   ist noch Code-Signing erforderlich.

Die App braucht weder einen Windows-Dienst noch Administratorrechte oder einen
Cloud-Server. Deinstallation: App schließen und den entpackten Programmordner
entfernen. Nutzerdaten bleiben bewusst erhalten.

## Aus dem Repository starten

Voraussetzungen: [uv](https://docs.astral.sh/uv/), Node.js 22+ und WebView2.
Im Repository-Stamm:

```powershell
Set-Location desktop
npm ci
npm run build
uv sync --locked
uv run carlearn-desktop
```

Portables ZIP lokal bauen:

```powershell
Set-Location desktop
.\build.ps1
```

Das Ergebnis liegt in `desktop\dist\CarLearn-Studio-windows-x64.zip`.
Der Build bündelt Python, Studio, native TTS-/MP3-Bibliotheken und die UI.
Beide Atkinson-Schriften für Kursvisuals werden mitgeliefert und dem Worker
über `CARLEARN_STUDIO_FONT_DIR` zugänglich gemacht; der Smoke-Test lädt sie wirklich.
Die Copilot-Laufzeit und verifizierte Piper-Stimmen werden bei Bedarf wie im
Studio heruntergeladen. Für den ersten Lauf also Internet und ausreichend
freien Speicher einplanen; Stimmen/Runtime sind nicht im ZIP enthalten.

## Anmeldung

Unter **Copilot & Logs**:

- **Copilot anmelden** öffnet die installierte Copilot CLI in einem separaten
  Konsolenfenster. Anmeldung dort interaktiv abschließen und danach
  **Anmeldung prüfen** wählen. Die CLI muss hierfür im PATH sein.
- Alternativ einen GitHub-Token mit Copilot-Berechtigung eingeben und
  **Sicher speichern** wählen. Ein beliebiger Repository-Token genügt nicht.
  Speicherung ausschließlich im **Windows Credential Manager**, Dienst
  `CarLearn Studio`, Konto `copilot`. Der Token wird nicht zurück an die UI gegeben.
- **Token entfernen** löscht nur diesen Tresoreintrag, nicht die CLI-Anmeldung.

Die erste Prüfung kann wegen des Runtime-Downloads länger dauern (Timeout:
120 Sekunden). Ohne Anmeldung schlägt die Erzeugung sichtbar fehl.
Keine Tokens in Kommandozeilen, Screenshots, Logs oder Git-Dateien eintragen.
Die Desktop-App setzt einen Tresor-Token nur in der isolierten Worker-Umgebung.

## Kurs erzeugen und fortsetzen

1. Unter **Kurs erstellen** eine HTTPS-URL von `learn.microsoft.com` eingeben:
   Zertifikat, Lernpfad, Modul oder einzelne Lerneinheit.
2. **Deutsch** oder **English** wählen. Beim Verlassen des URL-Felds erkennt die
   App **Prüfungscode** (z. B. `GH-200`, `AB-730`) und **Kurstitel** der Seite
   (nur die Kursseite wird gelesen, keine KI). Beides ist vorbelegt und
   änderbar; **Erkennen** liest erneut. Leer lassen bedeutet „automatisch“, ein
   geleerter, vorher erkannter Code entfernt ihn. Erlaubt sind Codes nach
   `^[A-Z]{2,5}-\d{2,4}$` und Titel bis 200 Zeichen ohne Steuerzeichen. Angezeigt
   wird überall „GH-200 · Titel“.
3. Optional **Hinweise zur Erstellung** eintragen (mehrzeilig, höchstens 2000
   Zeichen, Zähler unter dem Feld), z. B. „Mehr Praxisbeispiele“, „Prüfungsrelevante
   Begriffe wiederholen“ oder „Fachbegriffe auf Englisch lassen“. Copilot
   berücksichtigt sie bei Struktur und Text (Studio `instructions`). Nicht
   erlaubt sind Markup/Code und `<<<`/`>>>`. Die Hinweise stehen in der
   Produktionskarte, in der Bibliothek (aufklappbar) und im Paket
   (`authoringNotes`); **Produktion fortsetzen** verwendet die gespeicherten
   Hinweise. Geänderte Hinweise erzeugen neue Kapiteltexte, gleiche treffen den
   Entwurfs-Cache. Dann **Hörkurs erstellen** starten.
4. Die Karte **02 / Produktion** zeigt den Zustand als Plakette: **Läuft**,
   **Unterbrochen**, **Fehlgeschlagen** oder **Fertig**. Während der Worker
   arbeitet, pulsiert der Punkt der aktiven Phase, ein Schimmer läuft über den
   Fortschrittsbalken und „läuft seit m:ss“ zählt mit. Über der Phase steht der
   Kurstitel, sobald die Quellen gelesen sind. Darunter folgt der Titel des
   gerade bearbeiteten Kapitels mit Zähler, z. B. „Kapitel 1 von 8“, während das
   erste Kapitel entsteht (lange Titel werden gekürzt, der volle Titel steht im
   Tooltip), danach die letzte Statusmeldung. Bleibt eine neue Meldung länger
   als 60 s aus, erscheint der Hinweis **„Arbeitet noch …“**; lange Kapitel
   brauchen beim Vertonen so lange. Bei aktivierter Windows-Einstellung
   „Animationen reduzieren“ (`prefers-reduced-motion`) entfallen die Animationen,
   die Texte bleiben. Der Fortschritt wird persistent gespeichert.
5. **Anhalten** fordert einen kooperativen Abbruch an. Ein laufender Crawl-,
   Modell- oder Syntheseschritt kann noch Zeit benötigen. Beim Schließen wartet
   die App kurz und beendet notfalls den Worker.
6. Nach Anhalten, Fehler, Absturz, geschlossener App oder PC-Neustart zeigt die
   Produktionskarte beim nächsten Start **Unterbrochen** bzw.
   **Fehlgeschlagen** mit dem Button **Produktion fortsetzen ↻**. Das startet
   denselben Auftrag neu und übernimmt alles Fertige:
   - Kapiteltexte aus `drafts\` (kein erneuter Copilot-Aufruf),
   - vertonte Kapitel aus `audio\` (keine erneute Sprachsynthese).
   Visuals werden in Sekunden neu gerendert, Quellen neu gelesen. Ein Abbruch schon
   beim Quellenlesen (1 %) setzt deshalb einfach dort wieder an.
   **Verwerfen / neu starten** entfernt den Auftrag und trägt URL und Sprache
   wieder ins Formular ein. Die inhaltsadressierten Caches bleiben erhalten;
   unveränderte Kapitel werden also auch beim Neustart wiederverwendet.
   Alternativ geht das auch über **Bibliothek → Entwürfe & unterbrochene Aufträge**.

**Hintergrund:** Die Produktion läuft im eigenen Worker-Prozess, unabhängig von
der Ansicht. Wechsel zu Bibliothek, Koppeln oder Einstellungen unterbrechen sie
nicht. Solange sie läuft, zeigt die Seitenleiste **Produktion läuft · n %** mit
Kurstitel; ein Klick führt zurück zur Produktionskarte. Beenden nur über
**Anhalten** oder durch Schließen der App. Beim Schließen während einer
Produktion fragt die App nach („Produktion abbrechen und schließen?“, Standard:
Nein). Nach dem Schließen setzt **Produktion fortsetzen** wieder an.

Es läuft maximal ein Desktop-Auftrag gleichzeitig. Für einen kurzen Probelauf
eine einzelne Learn-Lerneinheit statt einer ganzen Zertifikatsseite verwenden.
Fehler und Unterbrechungen erscheinen explizit; unfertige Pakete werden weder als
fertig angezeigt noch über die Bibliothek freigegeben.

## Bibliothek und Übertragung

**Bibliothek** zeigt fertige Kurse als „Prüfungscode · Titel“ mit Sprache, Dauer
und Kapitelanzahl. **Im Explorer öffnen** öffnet den Paketordner; jede
`course.clpkg` kann auch über den Android-Dateiimport übertragen werden.
Unter dem Titel steht die eingegebene Original-URL (`originalUrl` im Paket);
**Original öffnen ↗** öffnet sie im Standardbrowser, z. B. um die Learn-Seite
erneut aufzurufen. Erstellungshinweise lassen sich dort aufklappen.

**Umbenennen** ändert Titel und Prüfungscode eines fertigen Kurses ohne neue
Produktion: Manifest und Cover werden neu geschrieben und das Paket mit dem
lokalen Ed25519-Schlüssel neu signiert (Studio `retitle_package`). Der
Originaltitel der Seite (`officialTitle`) bleibt erhalten und steht als Tooltip
bzw. im Formular. Liegt der Kurs schon auf dem Handy, zeigt die Karte
„Umbenannt – erneut senden“; das Handy ersetzt den Kurs dann und behält den
Hörfortschritt. Im Umbenennen-Formular bleibt die **Original-Adresse** sichtbar
und kann korrigiert werden (nur `https://` mit Hostname, höchstens 2048
Zeichen, ohne Leerzeichen, Anführungszeichen, `<>`, Backslash oder Backtick –
dieselbe Regel wie Studio und Android-Import). Die Korrektur wird wie Titel und
Code als `originalUrl` ins Paket geschrieben und neu signiert; nach erneutem
Senden sieht auch das Handy die neue Adresse.

### Vorschau-Player (Anhören)

**Anhören ▶** auf einer fertigen Karte öffnet den Kurs zum Probehören, bevor er
aufs Handy geht:

- Kapitelliste links, Wechsel per Klick; am Kapitelende geht es automatisch weiter.
- Abspielen/Pause, ±15 s, Positionsregler und Tempo 0,75×–2×.
- Visuals laufen synchron zu `cues.json` mit derselben Regel wie auf dem Handy
  (halboffene Bereiche, bei Überlappung gewinnt der später beginnende Cue). Vor
  dem ersten Cue erscheint das Cover.
- **Text einblenden** zeigt das Transkript (Segmente) mit hervorgehobener
  aktueller Stelle; Klick auf einen Absatz springt dorthin. Darunter stehen die
  Kernaussagen.

Sicherheit: Vor dem Abspielen prüft die App die Ed25519-Signatur des Manifests
gegen den eigenen Studio-Schlüssel, danach jede gelesene Datei gegen ihre
SHA-256 aus dem Manifest. Medienpfade sind auf `mp3/png/webp/jpg` beschränkt,
Texte mit Markup werden abgelehnt. Es wird nichts entpackt und nichts über das
Netz ausgeliefert: Audio und Bilder gehen als `data:`-URLs direkt an die
Oberfläche (CSP `media-src data:`). Fremde oder veränderte Pakete zeigen eine
Fehlermeldung statt abzuspielen.

Folgevorschlag (noch nicht umgesetzt): auffällige Stellen mit Zeitmarke
markieren und ein einzelnes Kapitel gezielt neu erzeugen.

### Löschen

**Löschen** steht an jedem Kurs in der Bibliothek, an abgebrochenen oder fehlgeschlagenen Aufträgen unter „Entwürfe“ und auf der Produktionskarte. Ein Bestätigungsdialog nennt Prüfungscode und Titel, z. B. „GH-200 · GitHub Actions“.

- Entfernt werden das Paket `course.clpkg` und der Auftragsordner `desktop-jobs\<id>` mit Status und Arbeitsdaten.
- Eine laufende Produktion wird nur nach ausdrücklicher Bestätigung („Anhalten und löschen“) beendet und dann gelöscht.
- Ein noch ausstehender Eintrag in der Handy-Outbox wird zurückgezogen.
- Auf dem Handy wird **nichts** gelöscht. Bereits importierte Kurse bleiben dort, bis du sie in der App entfernst.
- Der gemeinsame Kapitel- und Audio-Cache (`drafts\`, `audio\`) bleibt, damit eine erneute Erzeugung derselben URL schnell geht.

### An Handy senden

1. PC und Handy in dasselbe **private WLAN** bringen.
2. In der Bibliothek (oder in der fertigen Produktionskarte) **An Handy senden**.
   Die App startet die HTTPS-Freigabe bei Bedarf selbst und stellt den Kurs in
   die **Outbox**.
3. **Handy schon gekoppelt:** CarLearn auf dem Handy öffnen. Es fragt die Outbox
   ab, lädt den Kurs und bestätigt den Import. Die Karte zeigt nacheinander
   „Wartet aufs Handy“, „Wird übertragen … n %“, „Übertragen – das Handy
   importiert“ und **„Auf dem Handy ✓“**.
4. **Noch nicht gekoppelt:** Der QR-Code erscheint direkt oben in der Ansicht. In
   der CarLearn-App **QR-Code scannen**; danach geht es automatisch mit Schritt 3
   weiter.

Die Kopplung **bleibt über App-Neustarts erhalten**: TLS-Zertifikat
(Fingerprint), Signierschlüssel und Zugangstoken liegen persistent im
Datenordner, das gekoppelte Handy in `phone.json`. Ein erneuter Scan ist nicht
nötig. **Handy koppeln → Kopplung aufheben** widerruft den Zugang (Token wird
gelöscht); danach ist ein neuer Scan nötig. Nach einem Neustart ist die
Freigabe aus, bis wieder **An Handy senden** oder **Freigabe & QR-Code starten**
geklickt wird; wartende Kurse bleiben in der Outbox.

### Handy koppeln (Tab)

1. **Handy koppeln** öffnen. Die App erkennt die private IPv4-Adresse dieses PCs
   automatisch: Aktive WLAN- und Ethernet-Adapter mit Standard-Gateway kommen zuerst.
   Virtuelle Adapter (Hyper-V/vEthernet, WSL, VPN, Docker, Bluetooth) werden nie
   vorgewählt. Das zuletzt gekoppelte Handy-Netz wird bevorzugt.
2. **Freigabe & QR-Code starten** bindet HTTPS nur an diese Adresse, Port
   **8765**, und zeigt sofort den QR-Code mit Adresse, Port,
   Zertifikats-Fingerprint und Einmal-Token. Falls die Windows-Firewall fragt,
   nur das private Netzwerk zulassen.
3. In der Android-App **QR-Code scannen**. Ältere App-Versionen ohne Scanner:
   QR-Code mit einer Scanner-App öffnen; der `carlearn://`-Link öffnet CarLearn.
4. **Freigabe stoppen** beendet den Server. Ein Pairing-Code gilt genau einmal.

**Erweitert:** Bei mehreren passenden Adressen (z. B. WLAN und LAN) eine andere
wählen; manuelle Eingabe nur, wenn keine erkannt wird. **Netzwerk neu suchen**
liest die Adapter neu ein. Jede Adresse durchläuft dieselbe Prüfung: nur private
IPv4, kein Loopback, Link-Local, Multicast oder `0.0.0.0`. Die Gateway-Erkennung
nutzt nur die lokale Routing-Tabelle (UDP-`connect` ohne gesendetes Paket).

**QR-Codes sind Secrets. Nicht veröffentlichen.** Keine Bindung an `0.0.0.0`,
öffentliche IPs oder Hostnamen, keine Portweiterleitung. Der Server bindet unter
Windows exklusiv (`SO_EXCLUSIVEADDRUSE`): Ein zweiter Prozess kann Port 8765 nicht
mitbenutzen, sodass Anfragen nie bei einer veralteten Instanz landen.

### HTTPS-Schnittstelle

Unverändert aus Studio: `GET /pair`, `GET /jobs/<id>`, `GET /jobs/<id>/package`.
Alle weiteren Endpunkte verlangen das gepaarte Bearer-Token (sonst 401):

| Endpunkt | Antwort |
|---|---|
| `GET /library` | alle fertigen Pakete `{"packages":[…]}` |
| `GET /outbox` | nur zum Senden markierte Pakete (Zustand wartend/übertragend/gesendet) |
| `POST /outbox/<id>/received` (Body `{}`) | 204 nach erfolgreichem Import auf dem Handy; 404, wenn nicht in der Outbox |

Einträge: `id` (32 hex, passt zu `^[A-Za-z0-9_-]{1,64}$`), `title`, `examCode`,
`language`, `chapterCount`, `durationMs`, `sha256`, `sizeBytes`. Andere `POST`
liefern 405 (Freigabe bleibt ansonsten read-only). Pakete sind mit dem Schlüssel
signiert, dessen `publicKey` `/pair` liefert. Gleiche `id` mit neuer `sha256`
(Umbenennen) ersetzt den Kurs auf dem Handy. Ein Handy ohne Outbox-Unterstützung
behandelt 404 auf `/outbox` als „Studio ohne Outbox“. Der QR-URI bleibt
`carlearn://pair?host=&port=&fp=&token=`.

## Daten und Protokolle

Standard: `%LOCALAPPDATA%\CarLearnStudio`.

| Inhalt | Zweck |
|---|---|
| `desktop-jobs\<id>\request.json` | URL, Sprache, optional Titel/Prüfungscode und Erstellungshinweise; keine Zugangsdaten |
| `desktop-jobs\<id>\status.json` | Persistenter Auftragszustand |
| `desktop-jobs\<id>\course.clpkg` | Fertiges Paket |
| `drafts\` | Validierte Kapitelentwürfe zum Fortsetzen |
| `audio\` | Fertig vertonte Kapitel (MP3 + Zeitmarken, SHA-256-geprüft) zum Fortsetzen |
| `voices\` | Lokale, verifizierte TTS-Modelle |
| `signing.key`, `tls.key`, `access.token` | Private Studio-Identität; restriktive Windows-ACLs durch Studio |
| `phone.json` | Gekoppeltes Handy: Adresse, Kopplungs- und Zuletzt-gesehen-Zeit |
| `desktop.log` | Letzte 200 bereinigte Phasen-/Fehlermeldungen |

`CARLEARN_DESKTOP_HOME` kann für einen isolierten Datenordner gesetzt werden.
Die App überschreibt nicht den Standard-Datenordner einer separat laufenden
Studio-CLI. Signierschlüssel sichern: Nach Verlust muss das Handy neu gekoppelt werden.
Der Copilot-Token liegt **nicht** in diesem Datenordner, sondern im Windows-Tresor.

Die UI ist lokal gebündelt, hat keine CDN-Abhängigkeit, lädt keine Kurs-HTML-Seiten
und rendert Texte mit React-Escaping. Es gibt keine eigene UI-REST-API.
pywebview kann die lokalen statischen UI-Dateien intern über Loopback ausliefern;
dieser Server enthält keine Desktop-API. Die Bridge ist nur im lokalen WebView.
Die CSP sperrt Netzwerkzugriffe der UI; `unsafe-eval` wird für pywebviews
Bridge-Auswertung benötigt, nicht für Modellinhalte.

## Fehlerbehebung

| Symptom | Maßnahme |
|---|---|
| Fenster startet nicht / WebView2 fehlt | WebView2 Runtime prüfen; ganzes ZIP entpacken |
| „UI fehlt“ aus dem Quellcode | `npm ci` und `npm run build` in `desktop` ausführen |
| Nicht angemeldet | CLI-Anmeldung oder Copilot-berechtigten Tresor-Token prüfen |
| „Copilot CLI fehlt“ beim Anmelden | CLI installieren und PATH prüfen; alternativ Tresor-Token verwenden |
| Erster Lauf langsam | Stimmen/Runtime werden einmalig heruntergeladen; Speicher und Internet prüfen |
| ONNX-DLL-Fehler | Python 3.12 x64 und gelockte Abhängigkeiten verwenden; kein Upgrade auf sherpa-onnx 2.x |
| `FileNotFoundError … lexicon.de.yaml` (deutscher Kurs, ZIP) | ZIP ab dieser Version verwenden bzw. mit `build.ps1` neu bauen; Auftrag danach in der Bibliothek fortsetzen |
| Abbruch braucht Zeit | Laufender Schritt endet kooperativ; danach **Produktion fortsetzen** |
| „Arbeitet noch …“ bleibt lange stehen | Vertonung langer Kapitel dauert; Fortschritt kommt pro Kapitel. Bei Hängern App schließen und **Produktion fortsetzen** – Fertiges bleibt |
| Handy erreicht PC nicht | Unter „Erweitert“ die Adresse des gemeinsamen WLANs wählen; privates Netzwerk, Firewall-Port 8765, kein Gastnetz/AP-Isolation |
| Keine Adresse erkannt | PC mit dem Heimnetz verbinden, „Netzwerk neu suchen“ oder unter „Erweitert“ manuell eintragen |
| QR schon verwendet | Freigabe stoppen und erneut starten |
| „An Handy senden“ bleibt bei „Wartet aufs Handy“ | CarLearn auf dem Handy öffnen (gleiches WLAN); Firewall für Port 8765 im privaten Netz erlauben |
| Handy meldet „neu koppeln“ | Kopplung wurde aufgehoben oder Datenordner gewechselt: QR-Code erneut scannen |
| Port 8765 belegt | Eine andere CarLearn-Instanz/`carlearn-studio serve` läuft; diese beenden |
| Prüfungscode wird abgelehnt | Format wie `GH-200`; oder Feld leeren |
| Hinweise werden abgelehnt | Höchstens 2000 Zeichen, nur Text: kein HTML/Markup, keine Code-Blöcke, kein `<<<`/`>>>` |
| „Original öffnen“ fehlt | Ältere Aufträge ohne gespeicherte URL; unter **Umbenennen** eine `https://`-Adresse eintragen |
| Anhören meldet „Signatur ungültig“ | Paket wurde verändert oder mit einem anderen Datenordner/Schlüssel erzeugt; Kurs neu erzeugen |
| Löschen meldet „Datei in Benutzung“ | Vorschau-Player schließen bzw. laufende Übertragung abwarten und erneut löschen |
| Ältere Android-App zeigt keine PC-Bibliothek | Dateiimport nutzen, bis der Bibliotheks-Client installiert ist |

## Entwicklung und Qualität

```powershell
Set-Location desktop
uv run ruff check .
uv run ruff format --check src tests
uv run mypy
uv run pytest
npm run lint
npm test
npm run build
uv run python -m carlearn_desktop --selfcheck
uv run python -m carlearn_desktop --smoke
```

Tests ersetzen Copilot und Pipeline durch Fakes; ein HTTPS-Test nutzt ausschließlich
Loopback und prüft Pairing, Authentifizierung und Paketdownload. Kein echter
Modellzugriff in CI. `desktop-ci.yml` prüft Windows und lädt ein portables ZIP hoch.
`--selfcheck` entspricht `carlearn-studio selfcheck` (Version und Anzahl der
Lexikon-Einträge als JSON, Exit-Code ≠ 0 bei fehlendem Lexikon). `--smoke` prüft
zusätzlich die nativen gebündelten Imports, Schriften und das deutsche
Aussprache-Lexikon ohne Anmeldung oder Kurslauf; `build.ps1` führt beides am
fertigen EXE aus. Neue Datendateien in `studio/` müssen in `build.ps1` per
`--add-data` ergänzt werden. Fortschrittstexte kommen deutsch aus dem Studio
(`message`); `stage` und die übrigen Statusfelder bleiben unverändert.
Ein Rückwechsel auf das vorige portable ZIP verändert Nutzerdaten nicht.

### Sicherheitsgrenzen (OWASP-Check der Desktop-Integration)

Kein unabhängiger Penetrationstest. Geprüft wurden der neue Desktop-Code, seine
Trust-Grenzen und die automatisierten Regressionstests; unveränderte Studio- und
Android-Komponenten behalten ihre eigenen Sicherheitsprüfungen.

| Kategorie | Desktop-Kontrolle / verbleibende Grenze |
|---|---|
| A01 Zugriff | HTTPS-Paketliste und Downloads brauchen das gepaarte Token; keine freien Dateipfade in der Bridge |
| A02 Kryptografie | Windows-Tresor für Copilot; Studio-Ed25519, TLS und Fingerprint-Pinning wiederverwendet |
| A03 Injection | React-Escaping, CSP, keine Shell-Interpolation; ein Regressionstest prüft HTML in Fehlermeldungen |
| A04 Design | Netzwerkfreigabe opt-in, read-only; maximal ein Worker; keine unfertigen Pakete in der Liste |
| A05 Konfiguration | Konkrete private IPv4, kein Wildcard-Bind; UI nur lokal, kein Debug-WebView |
| A06 Komponenten | Gelockte Python/npm-Abhängigkeiten; npm-Produktionsaudit ohne Befund; kein vollständiger Python-CVE-Audit |
| A07 Anmeldung | Einmaliger Pairing-Code; gespeicherter Copilot-Token wird nie zurückgegeben; Anmeldung explizit prüfbar |
| A08 Integrität | Signierte Pakete und verifizierte Stimmen aus Studio; portables Programm noch ohne Code-Signing |
| A09 Protokolle | Bereinigte, begrenzte Phasen-/Fehlermeldungen; keine SDK-Debugausgaben oder Pairing-URIs |
| A10 SSRF | Desktop validiert über Studios URL-Allowlist; der Crawler prüft Redirects erneut |

Vor breiter Verteilung bleiben Code-Signing und ein vollständiger Abhängigkeits-
Advisory-Scan erforderlich. Native UI, Firewall-Dialog und Handy-Übertragung
brauchen zusätzlich einen beaufsichtigten Windows-/Gerätetest; CI allein beweist
diese Integrationsschritte nicht.
