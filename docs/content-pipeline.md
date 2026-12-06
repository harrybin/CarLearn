# Content-Pipeline: URL → Hörbuch + Visuals

Die Pipeline läuft vollständig in **CarLearn Studio** auf dem PC ([studio.md](studio.md), [ADR 002](adr/002-local-python-studio.md)). Einziger externer Dienst ist das KI-Modell über das GitHub Copilot SDK. Status: In M0 existiert das Gerüst (CLI, URL-Allowlist). Die Pipeline selbst wird in M2 umgesetzt. Den TTS-/MP3-/Visual-Teil validiert bereits jetzt der Prototyp [`tools/sample`](../tools/sample/README.md).

```mermaid
sequenceDiagram
  participant App as Handy-App
  participant S as Studio (PC)
  participant L as learn.microsoft.com
  participant C as Copilot (KI)
  App->>S: Auftrag {url} (gepinntes HTTPS, Pairing-Token)
  S->>L: Zertifikatsseite, Lernpfade, Module, Units (Allowlist, robots.txt, Rate-Limit)
  S->>C: Unit-Text (als untrusted markiert) + JSON-Schema
  C-->>S: Kapitel {segments[], keyTakeaways[], visuals[]} als JSON
  S->>S: Schema-Validierung, Visuals rendern (Pillow), TTS je Segment, MP3 + ID3-Kapitel
  S->>S: cues.json aus Sample-Zeitmarken, manifest.json + SHA-256, Ed25519-Signatur
  S-->>App: Fortschritt …, dann course.clpkg
  App->>App: PackageImporter (Validierung, Zip-Slip, Hashes, Signatur)
```

## Schritte

1. **Erfassen.** Der Crawler (httpx) liest die Zertifikatsseite und ihre Lernpfade, Module und Units samt „Skills measured“ mit Gewichtung. Die Learn Catalog API wird bevorzugt, HTML ist der Fallback. Erlaubt ist nur `https://learn.microsoft.com` (SSRF-Schutz, siehe `carlearn_studio.allowlist`). Der Crawler beachtet robots.txt und ein Rate-Limit.
2. **Strukturieren (KI).** Pro Unit entsteht ein Kapitel. Der Sprechtext ist hörtauglich: kurze Sätze, keine Tabellen, Abkürzungen beim ersten Auftreten ausgeschrieben, am Ende eine Zusammenfassung und **3 Merksätze**. Die Ausgabe ist JSON und wird gegen ein Schema validiert. Bei ungültiger Antwort wird bis zu zweimal neu angefragt, danach schlägt der Schritt fehl.
3. **Visuals.** Die KI liefert Visuals **nur als strukturiertes JSON** (Diagrammknoten, Begriffskarte, Vergleich, Merksatz) und nie als HTML, SVG oder Code. Eigener Code rendert daraus mit Pillow jeweils ein Handy-PNG (1600×1000) und ein Driving-PNG (800×800, ≤ ~6 Wörter, kontrastreich). Originalbilder von Learn werden nur mit `sourceUrl` übernommen.
4. **Verknüpfen.** Jeder Absatz erhält eine kursweit eindeutige `segmentId` (z. B. `c3-s2`). Visuals referenzieren `segmentIds`.
5. **Vertonen.** sherpa-onnx synthetisiert mit Piper `de_DE-thorsten-high` **Segment für Segment** (offline). Das Audio wird auf 24 kHz mono resampelt, zwischen den Segmenten liegt eine kurze Pause. `startMs/endMs` werden aus der Anzahl der Samples berechnet und sind daher exakt, ohne Forced Alignment. LAME (`lameenc`) kodiert mit 64 kbit/s. `mutagen` schreibt ID3-Kapitel (CHAP/CTOC). Details in [ADR 004](adr/004-offline-tts-mp3.md).
6. **Cues.** Pro Visual wird ein Cue `[start erstes Segment, end letztes Segment)` erzeugt.
7. **Paketieren.** Das Ergebnis ist `course.clpkg` ([Format](package-format.md)) mit SHA-256 für alle Dateien und einer Ed25519-Signatur über das Manifest.

## Guardrails

- Gecrawlte Inhalte gelten als **untrusted** (Prompt Injection). Sie stehen im Prompt klar abgegrenzt als Daten, nie als Anweisung.
- Das Ausgabeschema ist strikt: Unbekannte Felder werden abgelehnt, Texte ohne Markup, IDs als Pattern, Längenlimits.
- Die App validiert jedes Paket erneut ([package-format.md](package-format.md#validierungsregeln-app)). Was die Studio-Prüfung übersieht, fängt die App ab.
- Quellenangabe: `source.url`, `license` (CC BY 4.0) und `attribution` stehen im Manifest. Der Player zeigt sie an.
