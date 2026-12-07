# Design

Die Marke basiert auf dem **Original-Logo von harrybin** (Roboterkopf mit blauem Unendlichkeits-Visier und Hashtag). Das Logo wird nicht neu gezeichnet: alle Varianten sind aus `logo-ai-original.svg` abgeleitet.

| Datei | Zweck |
|---|---|
| `logo-ai-original.svg` | Unverändertes Original (https://harrybin.de/assets/logo-ai.svg), maßgebliche Quelle |
| `logo.svg` | App-Icon-Komposition im 108-dp-Raster: Verlaufsfläche + Original-Logo, skaliert in die 66-dp-Safe-Zone |
| `logo-monochrome.svg` | Einfarbig für Themed Icons und die Benachrichtigung in Android Auto (Visier ausgespart, Mund entfällt) |
| `play-icon.svg` / `play-icon-512.png` | Play-Store-Icon 512×512 (vollflächig, Play rundet selbst), zugleich Cover des Beispielkurses |
| `feature-graphic.svg` / `feature-graphic-1024x500.png` | Play-Store Feature Graphic |
| `core/designsystem/src/main/res/drawable/ic_launcher_{background,foreground,monochrome}.xml`, `app/src/main/res/mipmap-anydpi-v26/` | Adaptive Icon als Vector Drawables (Verlaufshintergrund, Logo-Vordergrund, monochrom/Themed) |
| `app/src/main/assets/packages/ab730.clpkg` → `visuals/` | Visual-Stil (Handy und Driving), erzeugt von `tools/sample` (`--restyle` rendert nur Bilder neu) |

App-Screenshots (Bibliothek und Player, Dark und Light) erzeugt `.\gradlew.bat :app:recordRoborazziDebug` per Robolectric/Roborazzi nach `app/src/test/screenshots/`.

PNG-Exporte entstehen mit resvg aus den SVGs, z. B. `uv run --with resvg-py --with pillow python …` (Schriften aus `core/designsystem/src/main/res/font` übergeben).

## Farben

Blau ist der einzige Akzent; Flächen sind Schwarz, Anthrazit und Grau, Texte hell. Türkis und Gelb gehören nicht mehr zur Marke.

| Rolle | Wert | Verwendung |
|---|---|---|
| Schwarz | `#06080E` | Tiefste Fläche, Verlaufsende, Text auf Blau |
| Ink | `#0C0E16` | Hintergrund (Dark Mode ist Standard), Driving Visuals |
| Graphit | `#1A1B24` / `#202129` | Karten, Container |
| Schiefer | `#30313D` / `#3A3B47` | Erhöhte Flächen, Merksatz-Box, Konturen |
| Blau | `#27BBED` | Primär- und Akzentfarbe, Fortschritt, aktive Elemente (Kontrast 8,7:1 auf Ink) |
| Silber | `#D7DAE3` | Sekundär: Visual-Marker in der Timeline, Merksatz-Titel |
| Hell | `#E8EAF0` | Text auf dunklen Flächen |
| Fehler | `#FF6B6B` (dark) / `#B3261E` (light) | Semantisch, bewusst nicht blau |

Light-Schema: Primär `#00658F` (≥ 6:1 auf Weiß), Hintergrund `#F4F5F8`, Text `#0C0E16`, Container `#E3E4EA`. Material 3 nutzt ein **eigenes Schema**, kein Dynamic Color, damit die Marke im Auto und auf dem Handy gleich wirkt. Dark ist Standard.

## Typografie

**Atkinson Hyperlegible** (Braille Institute, SIL OFL) ist auf maximale Lesbarkeit bei Sehschwäche und kurzen Blicken optimiert. Sie gilt für alle Texte in App und Visuals.

## Regeln für Driving Visuals (ADR 003)

- 800×800, Hintergrund Ink `#0C0E16`, Text hell, Akzentbalken Blau (Merksätze: Weiß), Kontrast ≥ 7:1
- höchstens ~6 Wörter, Schrift ≥ 64 px, kein Fließtext, keine Tabellen
- ein Gedanke pro Bild; das vollständige Diagramm gibt es nur auf dem Handy

## Style-Prompt (für generierte Konzeptbilder und Screens)

> Flat, modern, calm UI for an in-car learning app called "CarLearn". Near-black ink background (#0C0E16) with anthracite and graphite cards (#1A1B24, #30313D), a single bright blue accent (#27BBED), light grey text (#E8EAF0) set in Atkinson Hyperlegible. Generous spacing, rounded 24 px cards, simple line icons, no photos, no stock imagery, no other accent colors. Logo: the harrybin robot head with a blue infinity visor and hashtag (use the original asset, do not redraw).
