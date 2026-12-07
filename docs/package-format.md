# Paketformat `.clpkg` (Version 1)

Ein Lernpaket ist ein ZIP-Archiv. Es ist die **einzige Schnittstelle** zwischen CarLearn Studio und der App. Die App behandelt jedes Paket als **untrusted**, weil Inhalte aus gecrawlten Webseiten und einem KI-Modell stammen.

```
course.clpkg
├── manifest.json          Pflicht
├── cues.json              Pflicht
├── signature.ed25519      optional in v1 (Pflicht ab M2-Paketen aus Studio)
├── chapters/c1.mp3 …      MP3, 24 kHz mono 64 kbit/s
├── visuals/v1.png …       Handy-Visual (z. B. 1600×1000)
├── visuals/v1_drive.png … Driving Visual (512×512, kontrastreich, ≤ ~6 Wörter)
└── cover.png              optional
```

## `manifest.json`

```json
{
  "formatVersion": 1,
  "id": "ab730",
  "title": "AB-730 · KI im Arbeitsalltag",
  "subtitle": "Auszug",
  "language": "de-DE",
  "version": "1.0.0",
  "source": { "url": "https://learn.microsoft.com/…", "title": "…", "license": "CC BY 4.0", "attribution": "Microsoft Learn" },
  "cover": "cover.png",
  "chapters": [{
    "id": "c1", "title": "…", "audio": "chapters/c1.mp3", "durationMs": 38500,
    "segments": [{ "id": "c1-s1", "text": "…", "startMs": 0, "endMs": 7210 }],
    "keyTakeaways": ["…", "…", "…"]
  }],
  "visuals": [{
    "id": "v1", "kind": "diagram", "title": "…", "image": "visuals/v1.png", "drivingImage": "visuals/v1_drive.png",
    "caption": "…", "segmentIds": ["c1-s1"], "sourceUrl": "https://learn.microsoft.com/…"
  }],
  "files": { "chapters/c1.mp3": "<sha256 hex>", "visuals/v1.png": "<sha256 hex>" }
}
```

`kind` hat einen der Werte `diagram`, `termCard`, `comparison`, `image` oder `takeaway`.

`cover` ist optional. Studio-Pakete enthalten `visuals/cover.png` (512×512, Fahr-Stil: „CarLearn“ plus höchstens 6 Wörter Kurstitel). Fehlt `cover`, wie in älteren Paketen, zeigt die App vor dem ersten Cue das Driving Visual des frühesten Cues des Kapitels, ersatzweise das erste Visual des Kurses (`Course.coverArtwork`). Das Format bleibt dadurch v1-kompatibel.

### Offizieller Titel und Prüfungscode (optional, additiv)

```json
{ "title": "GitHub Actions", "examCode": "GH-200", "officialTitle": "GitHub Actions" }
```

- `examCode` ist optional und muss `^[A-Z]{2,5}-\d{2,4}$` entsprechen (z. B. `GH-200`, `AB-730`). Studio übernimmt ihn ausschließlich aus der Learn-Seite (eindeutiger `examUid=exam.<CODE>`-Link), nie aus der KI.
- `officialTitle` ist optional (max. 200 Zeichen, kein Markup) und hält den von Microsoft Learn veröffentlichten Titel fest (`<meta name="short_title">`, sonst `h1`).
- `title` bleibt der vom Nutzer editierbare Anzeigetitel ohne Code.
- Apps zeigen `examCode · title` (z. B. „GH-200 · GitHub Actions“), ohne Code nur `title`. Ältere Pakete ohne beide Felder bleiben gültig.
- Ein Umbenennen (`carlearn-studio retitle`) schreibt das Manifest und das Cover neu und signiert erneut; die Kurs-`id` bleibt, daher ersetzt der erneute Import den Kurs und behält den Fortschritt.

### Original-URL und Erstellungshinweise (optional, additiv)

```json
{ "originalUrl": "https://learn.microsoft.com/de-de/credentials/certifications/ai-business-professional/?practice-assessment-type=certification#certification-prepare-for-the-exam",
  "authoringNotes": "Fokus auf Prüfungsfragen" }
```

- `originalUrl` ist die vom Nutzer eingegebene URL, unverändert (inkl. Query und Fragment); `source.url` bleibt die kanonische Seite und bestimmt weiterhin die Kurs-`id`. Nur `https://`, max. 2048 Zeichen. Die App bietet „Original öffnen“ nur am Handy an, nie in Android Auto.
- `authoringNotes` sind die optionalen Hinweise des Nutzers zur Erstellung (max. 2000 Zeichen, kein Markup, keine `<<<`/`>>>`-Begrenzer). Sie dienen der Nachvollziehbarkeit; die App zeigt sie nur an.
- Pakete ohne beide Felder bleiben gültig.

## `cues.json`

```json
{ "chapters": { "c1": [ { "visualId": "v1", "startMs": 0, "endMs": 14000 } ] } }
```

Cues sind **halboffene** Intervalle `[startMs, endMs)`. Bei Überlappung gewinnt der zuletzt sortierte Cue (sortiert nach Start). Studio erzeugt Cues aus den Segment-Zeitmarken der Visuals: Ein Cue reicht vom Start des ersten bis zum Ende des letzten referenzierten Segments.

## Validierungsregeln (App)

`ManifestParser` und `PackageImporter` lehnen ein Paket ab, wenn eine der folgenden Regeln verletzt ist:

| Regel | Grenze |
|---|---|
| `formatVersion` | genau `1` |
| IDs (Kurs, Kapitel, Segment, Visual) | `[A-Za-z0-9_-]{1,64}`, eindeutig; Segment-IDs kurstweit eindeutig |
| Pfade | relativ, `^[A-Za-z0-9_-]+(/[A-Za-z0-9_.-]+)*\.ext`, kein `.`/`..`; Audio: `mp3`, Bilder: `png`, `webp`, `jpg` |
| Texte | max. 20 000 Zeichen, **kein Markup** (`<tag`) |
| URLs (`source.url`, `sourceUrl`) | nur `https://` |
| Zeitbereiche | `0 ≤ start < end ≤ durationMs` für Segmente und Cues |
| Referenzen | Visuals → existierende Segmente; Cues → existierende Kapitel und Visuals |
| Integrität | jede referenzierte Datei steht in `files` und ihr SHA-256 stimmt |
| ZIP | nur Meta-Dateien und gelistete Medien; ≤ 2 000 Einträge, ≤ 200 MiB pro Eintrag, ≤ 4 MiB pro JSON, ≤ 1 GiB gesamt (beim Entpacken gezählt) |
| Zip-Slip | Pfad-Whitelist plus Prüfung des kanonischen Pfads |
| Atomarität | Entpacken in ein Staging-Verzeichnis; erst nach erfolgreicher Validierung wird es an den Zielort verschoben (Update ersetzt den alten Stand) |

## Signatur (ab M2)

`signature.ed25519` enthält eine Ed25519-Signatur (Base64) über den SHA-256
der unveränderten UTF-8-Bytes von `manifest.json`. `files` enthält bei signierten
Studio-Paketen auch den SHA-256 von `cues.json`, damit manipulierte Zeitmarken
ebenso wie manipulierte Mediendateien erkannt werden. Der öffentliche Schlüssel
(32 rohe Bytes, Base64) wird über den per QR-Fingerprint gepinnten
Pairing-Endpunkt übertragen und in der App gespeichert. Benutzerimporte
benötigen eine gültige Signatur eines gepairten Studios; nur das ausdrücklich
vertrauenswürdige gebündelte Beispiel darf ohne Signatur geladen werden.

`language` ist der BCP-47-Sprachcode der Inhalte, z. B. `de-DE` oder `en-US`.
Die Pipeline-API nimmt dafür `de` oder `en` entgegen.

## Versionierung

- Ändert sich das Format inkompatibel, wird `formatVersion` erhöht. Die App lehnt unbekannte Versionen ab.
- Unbekannte JSON-Felder werden ignoriert. So sind additive Erweiterungen innerhalb von v1 möglich.
- `version` ist die Inhaltsversion. Ein Re-Import mit gleicher `id` ersetzt den Kurs, der Fortschritt bleibt erhalten.
