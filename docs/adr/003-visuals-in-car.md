# ADR 003 – Visuals im Auto als wechselndes Media-Session-Artwork

- Status: Akzeptiert
- Datum: 2026-12-06

## Kontext

Android Auto erlaubt Media-Apps keine frei gestalteten Bildschirme. Die Oberfläche (Browse-Liste, Now Playing) rendert Android Auto selbst. Gleichzeitig sollen Lernende passend zur gesprochenen Passage eine Visualisierung sehen. Die Fahrerablenkungsregeln (Driver Distraction Guidelines) verbieten lange Texte und komplexe Grafiken während der Fahrt.

## Entscheidung

- Jede Visualisierung hat zwei Darstellungen:
  - **Driving Visual** (`drivingImage`): quadratisch, kontrastreich (Ink `#0C0E16`, helle Schrift, blauer Akzent `#27BBED`), große Schrift, **höchstens ~6 Wörter**, keine Diagrammdetails.
  - **Vollbild** (`image`): vollständiges Diagramm, Tabelle oder Begriffskarte – nur auf dem Handy bzw. beim Parken.
- Im Auto wird das **Artwork der Media3-Session** beim Wechsel des aktiven Cues ausgetauscht (`MediaMetadata.artworkUri` über einen schreibgeschützten `ContentProvider`). Titel/Untertitel zeigen Kapitel und Kurs.
- Ohne aktiven Cue zeigt das Artwork das Kurs-Cover.

## Konsequenzen

- Der Cue-Wechsel löst ein `replaceMediaItem` mit neuen Metadaten aus; die Audiowiedergabe wird dabei nicht unterbrochen.
- Studio muss pro Visual beide PNGs erzeugen; das Paketformat enthält beide Pfade.
- Volle Diagramme im Auto wären ein Review-Risiko und werden bewusst nicht angeboten.
