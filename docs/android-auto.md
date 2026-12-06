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

Die DHU-Prüfung gehört zur Definition of Done. **Stand M1: Die DHU wurde in dieser Umgebung noch nicht ausgeführt.** Es gab weder ein verbundenes Gerät noch einen Emulator mit Play-Diensten. Die Logik dahinter (Browse-Baum, Suche, Cue-Wechsel) ist per Unit-Test abgedeckt. Die Prüfung im Auto steht noch aus.

1. Android Studio → SDK Manager → SDK Tools → **Android Auto Desktop Head Unit Emulator** installieren.
2. Auf dem Handy: Android-Auto-Einstellungen → mehrfach auf „Version“ tippen → **Entwicklereinstellungen** → „Unbekannte Quellen“ aktivieren → Menü „Server für Haupteinheit starten“.
3. Debug-APK installieren: `.\gradlew.bat :app:installDebug`.
4. Port weiterleiten und DHU starten:

   ```powershell
   adb forward tcp:5277 tcp:5277
   & "$env:LOCALAPPDATA\Android\Sdk\extras\google\auto\desktop-head-unit.exe"
   ```

## Checkliste (Driver Distraction & Media-Qualität)

- [ ] CarLearn erscheint im Launcher der DHU mit Logo und Namen.
- [ ] Browse: Wurzel → Weiterhören / Kurse → Kapitel; maximal 4 Ebenen, kurze Titel.
- [ ] Ein Kapitel startet ohne Handy-Interaktion; Play/Pause, ±15 s und Seek funktionieren.
- [ ] Das Artwork wechselt passend zu den Cues (Kapitel 1: v1 → v2 → v3 …) und bleibt gut lesbar, auch im Nachtmodus.
- [ ] Kein Lauftext und keine langen Texte auf dem Auto-Display.
- [ ] Die Custom Actions Lesezeichen und „Merksatz wiederholen“ funktionieren (Lesezeichen erscheint am Handy).
- [ ] Sprachsuche: „Spiele Kapitel 3 in CarLearn“ und „Spiele Prompts in CarLearn“.
- [ ] Nach einem Neustart der App setzt „Weiterhören“ an der letzten Position fort.
- [ ] Audio-Fokus: Navigationsansagen ducken die Wiedergabe, ein Anruf pausiert sie.
- [ ] Bei einem Fehler (Paket fehlt) erscheint eine verständliche Fehlermeldung statt eines Absturzes.
