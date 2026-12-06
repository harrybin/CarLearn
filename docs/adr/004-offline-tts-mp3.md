# ADR 004 – Offline-TTS mit sherpa-onnx/Piper und MP3 mit LAME

- Status: Akzeptiert
- Datum: 2026-12-06

## Kontext

TTS und MP3-Erzeugung müssen in eigenem Code laufen, ohne Cloud-Dienst (ADR 002). Die App braucht exakte Zeitmarken je Segment, um Visuals synchron einzublenden.

## Optionen

| Option | Bewertung |
|---|---|
| **sherpa-onnx + Piper `de_DE-thorsten-high`** | Offline, ONNX-Runtime, Wheels für Windows/Linux/macOS; Stimme CC0; gute deutsche Qualität |
| Coqui XTTS | Hohe Qualität, aber GPU-lastig, Lizenz (CPML) nicht frei |
| Windows SAPI | Nur Windows, Stimmenqualität gering, Lizenz an das OS gebunden |
| eSpeak NG | Frei, aber roboterhaft |

MP3: `lameenc` (LAME als Wheel, kein ffmpeg nötig) vs. ffmpeg-Subprozess (zusätzliche Binärabhängigkeit).

## Entscheidung

- **TTS:** sherpa-onnx mit Piper-Stimme `de_DE-thorsten-high` (CC0). Studio synthetisiert **Segment für Segment**; `startMs/endMs` ergeben sich exakt aus der Anzahl erzeugter Samples (plus definierter Pausen). Keine Wort-Zeitmarken aus der Engine nötig.
- **MP3:** `lameenc`, 24 kHz, mono, 64 kbit/s (CBR). ID3v2-Kapitel (CHAP/CTOC) per `mutagen`, damit auch fremde Player Kapitel anzeigen.
- Das Stimmmodell wird beim ersten Start von Studio heruntergeladen und per SHA-256 geprüft.

## Konsequenzen

- Keine Kosten pro Zeichen, kein Netz für TTS.
- Erzeugung läuft auf der CPU; Laufzeit ca. Echtzeitfaktor < 0,3 auf aktuellen PCs (in M2 zu messen).
- LAME-Encoder-Delay wird beim Berechnen der Cue-Zeiten berücksichtigt (gapless-Header/Padding), Test in M2.
