# Foreground service declarations

Evidence for Google Play's **Permissions for foreground services**
(`Berechtigungen fuer Dienste im Vordergrund`), package `harrybin.carlearn`.
These declarations describe the phone app; Android Auto is optional.

## Videos

| Permission | Public video URL after merge | Duration | Size |
| --- | --- | --- | --- |
| `FOREGROUND_SERVICE_MEDIA_PLAYBACK` | [Audiobook playback](https://github.com/harrybin/LearnOnTheRoad/blob/main/docs/play/media-playback.mp4) | 34.53 s | 529,833 bytes |
| `FOREGROUND_SERVICE_DATA_SYNC` | [Studio course download](https://github.com/harrybin/LearnOnTheRoad/blob/main/docs/play/data-sync.mp4) | 35.33 s | 558,359 bytes |

Both are short, silent H.264 MP4 screen recordings at 720 x 1280, below
10 MB each. They show only the bundled AB-730 example course on an isolated
emulator with no signed-in Google account or user content. The repository is
public; no Google sign-in is needed. The `main` URLs become valid **after merge**.
Before merge, use the same paths on the PR's head branch.
Verify both links in a signed-out browser before submitting the declaration;
opening a PR does not publish these paths on `main` or submit anything to Play.

The recordings use the unchanged debug build of main commit
`b4ff6cad07b19027a8ac90720d20f27a19f5e70e` on a fresh Android 15/API 35 emulator.
The installed app retains the production application ID; this is not a
Play-installed or release-signed build. No physical device or existing Studio
installation was modified.

### Playback demonstration

`media-playback.mp4` shows the library, a user selecting a chapter, the player,
leaving the app, and the system notification shade with active media controls
and advancing playback. The recording has no audio track.
During capture, the media session remained `PLAYING` in the background and
its reported position advanced from 8,310 ms to 18,256 ms.
The playback service was foreground with type `0x2` (`mediaPlayback`).

### Data sync demonstration

`data-sync.mp4` starts on a prepared course preview. The user taps
**Hoerbuch im Studio erzeugen**, leaves the app, and opens the notification
shade. The Studio notification shows preparation progress, then
**Lernpaket wird heruntergeladen**. The app is reopened at the end.
The successful worker result was separately checked:
**Lernpaket ist in der Bibliothek**.

For reproducible evidence without real AI jobs or user data, a temporary
loopback-only HTTPS Studio-protocol fixture supplies simulated job progress
and streams the bundled example package over a deliberately throttled
connection. It does **not** run the AI/TTS pipeline. Pairing uses a one-time
test token, a pinned self-signed TLS certificate and an ephemeral Ed25519
signing key. The sample manifest includes the cue-file checksum and is signed
with that test key. The **unmodified app** performs the real job submission,
polling, HTTPS download, signature/checksum validation and import.
Pairing details and keys are neither shown in the videos nor committed.
During capture, WorkManager's `SystemForegroundService` was foreground with
type `0x1` (`dataSync`), not merely a normal status notification.

## Recommended Play task categories

| Permission | Category |
| --- | --- |
| `FOREGROUND_SERVICE_MEDIA_PLAYBACK` | Media playback / Audiowiedergabe |
| `FOREGROUND_SERVICE_DATA_SYNC` | **Verarbeitung im Netzwerk -> Sonstiger** for the supplied Console choices; describe course-job monitoring and package download |

Google's [foreground service declaration guidance](https://support.google.com/googleplay/android-developer/answer/13392821?hl=en)
calls the matching DATA_SYNC use case **Network transfer: Upload or download**
(including server-side processing). If the Console offers that explicit
choice, prefer it over Other. This is **not backup/restore** and **not media
transcoding**: audio generation and encoding happen on the PC, not in this
Android worker. Network transfer is the best category for the recorded flow;
the signed local-file branch below is a separate **Lokale Verarbeitung ->
Import und Export** task if the Console asks to declare it separately.
The network recording does not demonstrate that local-file task.

### MEDIA_PLAYBACK justification (English, paste into Console)

LearnOnTheRoad plays audiobook chapters explicitly selected by the user and
continues playback when they switch apps or turn off the screen. A media
notification provides playback controls and the current chapter. Deferring or
interrupting the service would delay or stop the listening session.

### DATA_SYNC justification (English, paste into Console)

After the user starts a course job on their paired Studio PC, LearnOnTheRoad
monitors that job, downloads the resulting signed learning package over pinned
HTTPS, verifies it and imports it for offline use. The foreground notification
shows progress while the user leaves the app; deferring or interrupting the
work delays course availability and can require a transfer retry. The same
worker also handles receiving PC outbox packages and importing signed local
course files.

## What DATA_SYNC actually covers

[`StudioWorker`](../../app/src/main/kotlin/de/harrybin/learnontheroad/StudioWorker.kt)
uses a paired Studio endpoint and signing key in three branches:

1. **Course job:** submit a source URL (or resume an existing job), poll status
   every three seconds, download the completed `.clpkg`, verify its signature
   and checksums, and import it. An attempt retries after eight minutes of
   waiting; eligible transient network errors also retry.
2. **PC outbox:** download an offered package, verify its advertised size and
   SHA-256 plus its signature/content checksums, import it, then acknowledge
   receipt to the PC. The foreground app polls the outbox every five seconds;
   the worker continues the transfer after the app leaves the foreground.
3. **Signed local file:** verify/import a previously selected file using the
   paired Studio's signing key. This is local import, not network backup.

The network client is
[`PinnedStudioClient`](../../core/studio/src/main/kotlin/de/harrybin/learnontheroad/core/studio/PinnedStudioClient.kt);
it only permits local-network addresses and pins the paired TLS certificate.
This analysis concerns `StudioWorker`, not a claim that every separate Hermes
operation uses this worker or permission.

**Do not simply remove DATA_SYNC.** The
[`manifest`](../../app/src/main/AndroidManifest.xml) declares the permission and
WorkManager service type, and the worker passes `FOREGROUND_SERVICE_TYPE_DATA_SYNC`
to `ForegroundInfo`. Removing only the permission/type would leave these
foreground calls invalid on Android 14+. The fallback to a plain notification
after an `IllegalStateException` is not a replacement for the declared
foreground execution path. A future redesign could evaluate user-initiated
data-transfer jobs for downloads and ordinary bounded WorkManager work for
short local imports, with API 26-compatible behavior; that requires code and
lifecycle changes, not a declaration-only cleanup. No app code was changed.
