# Android Auto

LearnOnTheRoad is a phone-first Android learning app with optional **Android Auto media** support. This page covers the car side; on the phone the full Compose UI (library, player with full diagrams) is available. Android Auto renders the in-car UI itself. For that, the app provides the browse tree, playback, metadata and artwork via the Media3 `MediaLibraryService` (`core:playback/LearnOnTheRoadPlaybackService`). There are no custom screens in the car ([ADR 003](adr/003-visuals-in-car.md)).

## Declaration (`app/src/main/AndroidManifest.xml`)

- `com.google.android.gms.car.application` → `res/xml/automotive_app_desc.xml` (`<uses name="media"/>`)
- `com.google.android.gms.car.notification.SmallIcon` → monochrome logo
- Service `LearnOnTheRoadPlaybackService` with the intent filters `androidx.media3.session.MediaLibraryService` and `android.media.browse.MediaBrowserService`, `foregroundServiceType="mediaPlayback"`
- `MainActivity` with `android.media.action.MEDIA_PLAY_FROM_SEARCH` so that voice commands are found. The session resolves the search itself.
- `ArtworkProvider` (`content://<applicationId>.artwork/…`): read-only, serves only images listed in manifests. Android Auto loads artwork by URI from another process.

## Browse tree

| Media ID | Content |
|---|---|
| `root` | Root (categories as a grid) |
| `continue` | Continue listening: last played chapter with position |
| `courses` | All courses |
| `course/<courseId>` | Chapters of a course (list) |
| `chapter/<courseId>/<chapterId>` | Playable chapter |

## During playback

- **Driving visual as artwork.** When the active cue changes, the service sets the session artwork to `drivingImage`: 800×800, high contrast, ≤ ~6 words. Without an active cue, the course cover is shown.
- **Subtitles.** Metadata shows only the chapter and course title, not the running text. Reading while driving should be avoided.
- **Buttons.** "15 s back" (`SLOT_BACK`); in the overflow "Bookmark" and "Repeat key takeaway" (jumps to the start of the passage for the current visual) (custom commands `de.harrybin.carlearn.BOOKMARK` / `REPEAT_PASSAGE`). The sleep timer (`SLEEP_TIMER`, extra `minutes`) can be operated on the phone.
- **Voice search** ("Hey Google, spiele Prompts in LearnOnTheRoad") runs via `onSearch`/`onSetMediaItems` with `BrowseTree.search()`. It searches course and chapter titles; "Kapitel 3" is recognized as a chapter number. An empty search resumes "Continue listening".
- **Resumption.** `onPlaybackResumption` resumes at the saved position.

The phone's media controls use the same reduced artwork as Android Auto; this
is a phone screenshot, not a DHU capture:

<img src="images/phone-media-controls.png" alt="Phone media controls with the current reduced driving visual as artwork" width="540">

## Testing with the Desktop Head Unit (DHU)

The DHU check is part of the Definition of Done.

**Result M1 (06.12.2026):** DHU 2.0 (Windows), Pixel 9 Pro with Android 17 and Android Auto 18.2, debug build via USB/ADB, 1280×720. Checked: launcher, browse tree, playback of the AB-730 package, artwork change per cue, automatic chapter change and "Continue listening". One bug surfaced: "Continue listening" stayed empty after playback because Android Auto caches browse results. The service now calls `notifyChildrenChanged("continue")` as soon as the last played chapter changes. This has been re-checked in the DHU. Open items are listed in the checklist below.

### Canvas extension "Android Auto"

`.github/extensions/android-auto/` contains a canvas extension for the GitHub Copilot app (taken from alfather, harrybin/alfatherapp#17). It starts and stops the DHU with selectable resolution, DPI and input (touch, rotary controller or both). It sets up `adb forward tcp:5277` and sends debug commands (home, back, day/night, driving restrictions, audio/video focus, microphone). The installed package stays `harrybin.carlearn`; the renamed activity is `de.harrybin.learnontheroad.MainActivity`. Package, activity and service names are shared by the runtime and tests through `settings.mjs` (`app`).

```powershell
cd .github\extensions\android-auto
node --test settings.test.mjs
```

Prerequisites: `adb` on the `PATH`, the DHU in the SDK and exactly one authorized device.

### Manual

1. Android Studio → SDK Manager → SDK Tools → install **Android Auto Desktop Head Unit Emulator**.
2. On the phone: Android Auto settings → tap "Version" several times → **Developer settings** → enable "Unknown sources" → menu "Start head unit server".
3. Install the debug APK: `.\gradlew.bat :app:installDebug`.
4. Forward the port and start the DHU:

   ```powershell
   adb forward tcp:5277 tcp:5277
   & "$env:LOCALAPPDATA\Android\Sdk\extras\google\auto\desktop-head-unit.exe" --adb
   ```

   In the DHU console, `screenshot <datei>.png` creates a screenshot. Crop out the map half before sharing, because it shows the location.

Some Google Play emulator images contain only the Android Auto stub, which
opens Play sign-in instead of head-unit settings. A real DHU capture requires
the full Android Auto client and an enabled head-unit server; a phone media
notification is not a substitute for verifying the DHU.

## Checklist (driver distraction & media quality)

Status: DHU run on 06.12.2026, [x] = checked in the DHU.

- [x] App appears in the DHU launcher with logo and name (verified before rename; recheck renamed build).
- [x] Browse: root → Continue listening / Courses → Chapters; at most 4 levels, short titles.
- [x] A chapter starts without phone interaction; play/pause works, and playback continues automatically at the end of a chapter. (±15 s and seek not yet checked manually.)
- [x] The artwork changes in line with the cues (chapter 1: "Prompt, Modell, Antwort" → "Stark, aber immer prüfen") and is easy to read. (Night mode still open.)
- [x] No scrolling text and no long texts on the car display.
- [ ] The custom actions Bookmark and "Repeat key takeaway" work (bookmark appears on the phone). Both buttons are shown; their effect has not been checked yet.
- [ ] Voice search: "Spiele Kapitel 3 in LearnOnTheRoad" and "Spiele Prompts in LearnOnTheRoad". The DHU cannot simulate real voice input; the logic is covered by unit tests.
- [x] After an app restart, "Continue listening" resumes at the last position; the list updates when the chapter changes.
- [ ] Audio focus: navigation prompts duck playback, a call pauses it.
- [ ] On an error (package missing), an understandable error message appears instead of a crash.

## DHU run with a real course (07.12.2026)

Pixel with the imported AB-730 course `learn-9c30bdc91d3c53d1ceb34812` (55 chapters, "Microsoft zertifiziert: AI Business Professional"), controlled only via ADB and DHU. The build from the Studio session was installed. The app was not reinstalled so that the imported course was preserved.

- [x] The course appears under "Courses" next to the sample course. The chapter list is scrollable and offers A–Z jumping.
- [x] Chapters start, "Next" jumps across chapter boundaries (chapter 1 → 19).
- [x] The cue artworks change in the blue/anthracite design: background #06080E, blue bar #27BBED, white text, at most about 6 words. Chapter 19 shows "Geschäftskonto zuerst", "Kontext beachten" and "Sicher starten" in sequence.
- [x] "Continue listening" updates on chapter change and resumes at the saved position.
- **Bug, fixed in `9aac0a5`:** When resuming via "Continue listening" in the middle of a cue, the artwork stayed empty. The playback service remembered the last cue key. The newly set MediaItem of the same chapter has no artwork, but the key was unchanged. The service now compares the desired artwork directly with the current MediaItem. Re-checked on the device (see below).
- **Finding, fixed:** Before the first cue, the artwork stayed empty because the course has no `cover`. Studio now generates `visuals/cover.png`. For packages without a cover, the app shows the driving visual of the earliest cue in the chapter or the first course visual (see `docs/package-format.md`).
- **Finding, fixed:** In the installed Studio build, the rail icon and accent still showed the old logo and mint. The rebranding (`e687147`) is included in the Studio branch via merge `223ee0b`.

### Re-check with the merged build

Tested on a Pixel 9 Pro with DHU 2.0 (800 × 480). The app was updated via `adb install -r`; app ID, signature SHA-256 and versionCode were the same. Courses and `listening.json` were preserved unchanged.

- **Resume:** Confirmed. On connecting, the DHU resumed chapter c19 ("Zugriff auf Microsoft Copilot Chat") at 2:19. The artwork of the active cue c19-v3 ("Sicher starten") appeared immediately.
- **Cover fallback:** Confirmed. In chapter c20, the first cue only starts at 0:57. At 0:16, the player nevertheless shows the driving visual "Fragen, prüfen, fortsetzen" and no empty artwork. The library on the phone also shows the fallback cover for the real course.
- **Branding:** Confirmed. Rail and player icons show the new logo; the app uses the blue accent.
- **Limits:** The existing real course does not yet contain a `cover`; the Studio cover only applies to newly generated packages. Voice search, audio focus (e.g. navigation prompts) and the custom actions were not checked in this run. Because the DHU session resumed playback, the saved listening position moved as expected (c20, 0:34).

## Player layout

The chips below the transport buttons (speed, timer, bookmark, repeat) are in a `FlowRow` and have single-line labels. At 411 dp, "Nochmal" (Repeat) previously wrapped character by character. Now the whole chip moves to the next line. The regression test is `BrandScreenshotTest.playerChipLabelsStayOnOneLine`.
