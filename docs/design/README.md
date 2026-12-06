# Design

| Datei | Zweck |
|---|---|
| `logo.svg` | Hauptlogo (Lenkrad mit Schallwellen-Speichen und Doktorhut-Akzent) |
| `logo-monochrome.svg` | Einfarbig, für Themed Icons und die Benachrichtigung in Android Auto |
| `play-icon-512.png` | Play-Store-Icon 512×512, zugleich Cover des Beispielkurses |
| `feature-graphic.svg` / `feature-graphic-1024x500.png` | Play-Store Feature Graphic |
| `core/designsystem/src/main/res/drawable/ic_launcher_{foreground,monochrome}.xml`, `app/src/main/res/mipmap-anydpi-v26/` | Adaptive Icon (Vordergrund, Nachtblau-Hintergrund, monochrom/Themed) als Vector Drawables |
| `app/src/main/assets/packages/ab730.clpkg` → `visuals/` | Visual-Stil (Handy und Driving), erzeugt von `tools/sample` |

## Farben

| Rolle | Wert | Verwendung |
|---|---|---|
| Nachtblau | `#0E1A2B` | Hintergrund (Dark Mode ist Standard), Driving Visuals |
| Nachtblau erhöht | `#172840` / `#22385A` | Flächen, Karten (App); Driving Visuals nutzen `#18283E` |
| Türkis | `#19C3B1` | Primär- und Akzentfarbe, aktive Marker, Fortschritt |
| Warmgelb | `#FFC845` | Merksätze, Lesezeichen, Highlights |

Material 3 nutzt ein **eigenes Schema**, kein Dynamic Color, damit die Marke im Auto und auf dem Handy gleich wirkt. Ein Light-Schema existiert, Dark ist Standard.

## Typografie

**Atkinson Hyperlegible** (Braille Institute, SIL OFL) ist auf maximale Lesbarkeit bei Sehschwäche und kurzen Blicken optimiert. Sie gilt für alle Texte in App und Visuals.

## Regeln für Driving Visuals (ADR 003)

- 800×800, Hintergrund Nachtblau, Text weiß oder Türkis, Kontrast ≥ 7:1
- höchstens ~6 Wörter, Schrift ≥ 64 px, kein Fließtext, keine Tabellen
- ein Gedanke pro Bild; das vollständige Diagramm gibt es nur auf dem Handy

## Style-Prompt (für generierte Konzeptbilder und Screens)

> Flat, modern, calm UI for an in-car learning app called "CarLearn". Deep night-blue background (#0E1A2B), teal accent (#19C3B1), warm yellow highlights (#FFC845), white text set in Atkinson Hyperlegible. Generous spacing, rounded 24 px cards, simple line icons, no gradients except a subtle night-blue vignette, no photos, no stock imagery. Logo: a stylized steering wheel whose spokes are sound waves forming a headphone band, with a small graduation-cap accent on top.
