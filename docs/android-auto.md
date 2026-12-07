# Android Auto

CarLearn ist eine **Media-App** für Android Auto. Die Oberfläche im Auto rendert Android Auto selbst. Die App liefert dafür Browse-Baum, Wiedergabe, Metadaten und Artwork über den Media3-`MediaLibraryService` (`core:playback/CarLearnPlaybackService`). Eigene Bildschirme gibt es im Auto nicht ([ADR 003](adr/003-visuals-in-car.md)).

## Deklaration (`app/src/main/AndroidManifest.xml`)

- `com.google.android.gms.car.application` → `res/xml/automotive_app_desc.xml` (`<uses name="media"/>`)
- `com.google.android.gms.car.notification.SmallIcon` → monochromes Logo
- Service `CarLearnPlaybackService` mit den Intent-Filtern `androidx.media3.session.MediaLibraryService` und `android.media.browse.MediaBrowserService`, `foregroundServiceType="mediaPlayback"`
- `MainActivity` mit `android.media.action.MEDIA_PLAY_FROM_SEARCH`, damit Sprachbefehle gefunden werden. Die Suche selbst löst die Session auf.
- `ArtworkProvider` (`content://<applicationId>.artwork/…`): nur lesend, liefert nur Bilder, die in Manifesten gelistet sind. Android Auto lädt Artwork per URI aus einem anderen Prozess.

## Browse-Baum

| Media-ID | Inhalt |
|---|---|
| `root` | Wurzel (Kategorien als Grid) |
| `continue` | Weiterhören: zuletzt gehörtes Kapitel mit Position |
| `courses` | Alle Kurse |
| `course/<courseId>` | Kapitel eines Kurses (Liste) |
| `chapter/<courseId>/<chapterId>` | abspielbares Kapitel |

## Während der Wiedergabe

- **Driving Visual als Artwork.** Ändert sich der aktive Cue, setzt der Service das Artwork der Session auf `drivingImage`: 800×800, kontrastreich, ≤ ~6 Wörter. Ohne aktiven Cue wird das Kurs-Cover gezeigt.
- **Untertitel.** Metadaten zeigen nur Kapitel- und Kurstitel, nicht den laufenden Text. Lesen während der Fahrt soll vermieden werden.
- **Tasten.** „15 s zurück“ (`SLOT_BACK`); im Overflow „Lesezeichen“ und „Merksatz wiederholen“ (springt an den Anfang der Passage zum aktuellen Visual) (Custom Commands `de.harrybin.carlearn.BOOKMARK` / `REPEAT_PASSAGE`). Der Sleep-Timer (`SLEEP_TIMER`, Extra `minutes`) ist am Handy bedienbar.
- **Sprachsuche** („Hey Google, spiele Prompts in CarLearn“) läuft über `onSearch`/`onSetMediaItems` mit `BrowseTree.search()`. Gesucht wird in Kurs- und Kapiteltiteln; „Kapitel 3“ wird als Kapitelnummer erkannt. Eine leere Suche setzt „Weiterhören“ fort.
- **Wiederaufnahme.** `onPlaybackResumption` setzt an der gespeicherten Position fort.

## Test mit der Desktop Head Unit (DHU)

Die DHU-Prüfung gehört zur Definition of Done.

**Ergebnis M1 (06.12.2026):** DHU 2.0 (Windows), Pixel 9 Pro mit Android 17 und Android Auto 18.2, Debug-Build per USB/ADB, 1280×720. Geprüft wurden Launcher, Browse-Baum, Wiedergabe des AB-730-Pakets, Artwork-Wechsel je Cue, automatischer Kapitelwechsel und „Weiterhören“. Dabei fiel ein Fehler auf: „Weiterhören“ blieb nach dem Abspielen leer, weil Android Auto Browse-Ergebnisse cached. Der Service meldet jetzt `notifyChildrenChanged("continue")`, sobald das zuletzt gehörte Kapitel wechselt. Das ist in der DHU nachgeprüft. Offene Punkte stehen unten in der Checkliste.

### Canvas-Extension „Android Auto“

Unter `.github/extensions/android-auto/` liegt eine Canvas-Extension für die GitHub-Copilot-App (übernommen aus alfather, harrybin/alfatherapp#17). Sie startet und stoppt die DHU mit wählbarer Auflösung, DPI und Eingabe (Touch, Dreh-Drück-Steller oder beides). Sie richtet `adb forward tcp:5277` ein und sendet Debug-Befehle (Home, Zurück, Tag/Nacht, Fahrbeschränkungen, Audio-/Video-Fokus, Mikrofon). CarLearn-spezifisch zeigt sie an, ob `de.harrybin.carlearn` installiert ist, und öffnet die App per `am start` auf dem Handy (`.MainActivity`). Paket-, Activity- und Service-Namen stehen in `settings.mjs` (`app`).

```powershell
cd .github\extensions\android-auto
node --test settings.test.mjs
```

Voraussetzungen: `adb` im `PATH`, DHU im SDK und genau ein freigegebenes Gerät.

### Manuell

1. Android Studio → SDK Manager → SDK Tools → **Android Auto Desktop Head Unit Emulator** installieren.
2. Auf dem Handy: Android-Auto-Einstellungen → mehrfach auf „Version“ tippen → **Entwicklereinstellungen** → „Unbekannte Quellen“ aktivieren → Menü „Server für Haupteinheit starten“.
3. Debug-APK installieren: `.\gradlew.bat :app:installDebug`.
4. Port weiterleiten und DHU starten:

   ```powershell
   adb forward tcp:5277 tcp:5277
   & "$env:LOCALAPPDATA\Android\Sdk\extras\google\auto\desktop-head-unit.exe" --adb
   ```

   In der DHU-Konsole erzeugt `screenshot <datei>.png` einen Screenshot. Vor dem Teilen die Kartenhälfte wegschneiden, denn sie zeigt den Standort.

## Checkliste (Driver Distraction & Media-Qualität)

Stand: DHU-Lauf am 06.12.2026, [x] = in der DHU geprüft.

- [x] CarLearn erscheint im Launcher der DHU mit Logo und Namen.
- [x] Browse: Wurzel → Weiterhören / Kurse → Kapitel; maximal 4 Ebenen, kurze Titel.
- [x] Ein Kapitel startet ohne Handy-Interaktion; Play/Pause funktioniert, am Kapitelende geht es automatisch weiter. (±15 s und Seek noch nicht manuell geprüft.)
- [x] Das Artwork wechselt passend zu den Cues (Kapitel 1: „Prompt, Modell, Antwort“ → „Stark, aber immer prüfen“) und ist gut lesbar. (Nachtmodus noch offen.)
- [x] Kein Lauftext und keine langen Texte auf dem Auto-Display.
- [ ] Die Custom Actions Lesezeichen und „Merksatz wiederholen“ funktionieren (Lesezeichen erscheint am Handy). Beide Schaltflächen werden angezeigt; die Wirkung ist noch nicht geprüft.
- [ ] Sprachsuche: „Spiele Kapitel 3 in CarLearn“ und „Spiele Prompts in CarLearn“. Die DHU kann keine echte Spracheingabe simulieren; die Logik ist per Unit-Test abgedeckt.
- [x] Nach einem Neustart der App setzt „Weiterhören“ an der letzten Position fort; die Liste aktualisiert sich beim Kapitelwechsel.
- [ ] Audio-Fokus: Navigationsansagen ducken die Wiedergabe, ein Anruf pausiert sie.
- [ ] Bei einem Fehler (Paket fehlt) erscheint eine verständliche Fehlermeldung statt eines Absturzes.

## DHU-Lauf mit echtem Kurs (07.12.2026)

Pixel mit importiertem AB-730-Kurs `learn-9c30bdc91d3c53d1ceb34812` (55 Kapitel, „Microsoft zertifiziert: AI Business Professional“), gesteuert nur per ADB und DHU. Installiert war der Build der Studio-Session. Die App wurde nicht neu installiert, damit der importierte Kurs erhalten bleibt.

- [x] Der Kurs erscheint unter „Kurse“ neben dem Beispielkurs. Die Kapitelliste ist scrollbar und bietet A–Z-Sprung.
- [x] Kapitel starten, „Weiter“ springt über Kapitelgrenzen (Kapitel 1 → 19).
- [x] Die Cue-Artworks wechseln im Blau-Anthrazit-Design: Hintergrund #06080E, blauer Balken #27BBED, weiße Schrift, höchstens etwa 6 Wörter. Kapitel 19 zeigt nacheinander „Geschäftskonto zuerst“, „Kontext beachten“ und „Sicher starten“.
- [x] „Weiterhören“ aktualisiert sich beim Kapitelwechsel und setzt an der gespeicherten Position fort.
- **Fehler, behoben in `9aac0a5`:** Beim Fortsetzen über „Weiterhören“ mitten in einem Cue blieb das Artwork leer. `CarLearnPlaybackService` merkte sich den letzten Cue-Schlüssel. Das neu gesetzte MediaItem desselben Kapitels hat kein Artwork, der Schlüssel war aber unverändert. Der Dienst vergleicht jetzt das gewünschte Artwork direkt mit dem aktuellen MediaItem. Auf dem Gerät nachgeprüft (siehe unten).
- **Befund, behoben:** Vor dem ersten Cue blieb das Artwork leer, weil der Kurs kein `cover` hat. Studio erzeugt jetzt `visuals/cover.png`. Für Pakete ohne Cover zeigt die App das Driving Visual des frühesten Cues im Kapitel bzw. das erste Kurs-Visual (siehe `docs/package-format.md`).
- **Befund, behoben:** Im installierten Studio-Build zeigten Rail-Icon und Akzent noch das alte Logo und Mint. Das Rebranding (`e687147`) ist per Merge `223ee0b` im Studio-Branch enthalten.

### Nachprüfung mit zusammengeführtem Build

Getestet auf einem Pixel 9 Pro mit DHU 2.0 (800 × 480). Die App wurde per `adb install -r` aktualisiert; App-ID, Signatur-SHA-256 und versionCode waren gleich. Kurse und `listening.json` blieben unverändert erhalten.

- **Fortsetzen:** Bestätigt. Beim Verbinden setzte die DHU Kapitel c19 („Zugriff auf Microsoft Copilot Chat“) bei 2:19 fort. Sofort erschien das Artwork des aktiven Cues c19-v3 („Sicher starten“).
- **Cover-Fallback:** Bestätigt. In Kapitel c20 liegt der erste Cue erst bei 0:57. Bei 0:16 zeigt der Player trotzdem das Driving Visual „Fragen, prüfen, fortsetzen“ und kein leeres Artwork. Die Bibliothek auf dem Handy zeigt für den echten Kurs ebenfalls das Fallback-Cover.
- **Branding:** Bestätigt. Rail- und Player-Icon zeigen das neue Logo; die App nutzt den blauen Akzent.
- **Grenzen:** Der vorhandene echte Kurs enthält noch kein `cover`; das Studio-Cover greift erst bei neu erzeugten Paketen. Sprachsuche, Audiofokus (z. B. Navigationsansagen) und die Custom Actions wurden in diesem Lauf nicht geprüft. Da die DHU-Sitzung die Wiedergabe fortsetzte, hat sich die gespeicherte Hörposition regulär verschoben (c20, 0:34).

## Player-Layout

Die Chips unter den Transport-Tasten (Tempo, Timer, Merken, Nochmal) liegen in einer `FlowRow` und haben einzeilige Labels. Bei 411 dp brach „Nochmal“ vorher zeichenweise um. Jetzt rutscht der ganze Chip in die nächste Zeile. Den Regressionstest liefert `BrandScreenshotTest.playerChipLabelsStayOnOneLine`.
