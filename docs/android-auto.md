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
