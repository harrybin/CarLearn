# Package format `.clpkg` (version 1)

A learning package is a ZIP archive. It is the **only interface** between LearnOnTheRoad Studio and the app. The app treats every package as **untrusted**, because the content comes from crawled web pages and an AI model. The rename does not change `.clpkg`, MIME types, schema versions or signatures ([ADR 006](adr/006-learnontheroad-rename.md)).

```
course.clpkg
├── manifest.json          required
├── cues.json              required
├── signature.ed25519      optional in v1 (required from M2 packages from Studio)
├── chapters/c1.mp3 …      MP3, 24 kHz mono 64 kbit/s
├── visuals/v1.png …       phone visual (e.g. 1600×1000)
├── visuals/v1_drive.png … driving visual (512×512, high contrast, ≤ ~6 words)
└── cover.png              optional
```

## `manifest.json`

```json
{
  "formatVersion": 1,
  "id": "ab730",
  "title": "AB-730 · KI im Arbeitsalltag",
  "subtitle": "Auszug",
  "language": "de-DE",
  "version": "1.0.0",
  "source": { "url": "https://learn.microsoft.com/…", "title": "…", "license": "CC BY 4.0", "attribution": "Microsoft Learn" },
  "cover": "cover.png",
  "chapters": [{
    "id": "c1", "title": "…", "audio": "chapters/c1.mp3", "durationMs": 38500,
    "segments": [{ "id": "c1-s1", "text": "…", "startMs": 0, "endMs": 7210 }],
    "keyTakeaways": ["…", "…", "…"]
  }],
  "visuals": [{
    "id": "v1", "kind": "diagram", "title": "…", "image": "visuals/v1.png", "drivingImage": "visuals/v1_drive.png",
    "caption": "…", "segmentIds": ["c1-s1"], "sourceUrl": "https://learn.microsoft.com/…"
  }],
  "files": { "chapters/c1.mp3": "<sha256 hex>", "visuals/v1.png": "<sha256 hex>" }
}
```

`kind` has one of the values `diagram`, `termCard`, `comparison`, `image` or `takeaway`.

`cover` is optional. Studio packages contain `visuals/cover.png` (512×512, driving style: "LearnOnTheRoad" plus at most 6 words of the course title). If `cover` is missing, as in older packages, the app shows the driving visual of the chapter's earliest cue before the first cue, or failing that the first visual of the course (`Course.coverArtwork`). This keeps the format v1-compatible.

### Official title and exam code (optional, additive)

```json
{ "title": "GitHub Actions", "examCode": "GH-200", "officialTitle": "GitHub Actions" }
```

- `examCode` is optional and must match `^[A-Z]{2,5}-\d{2,4}$` (e.g. `GH-200`, `AB-730`). Studio takes it exclusively from the Learn page (unambiguous `examUid=exam.<CODE>` link), never from the AI.
- `officialTitle` is optional (max. 200 characters, no markup) and records the title published by Microsoft Learn (`<meta name="short_title">`, otherwise `h1`).
- `title` remains the user-editable display title without the code.
- Apps show `examCode · title` (e.g. "GH-200 · GitHub Actions"), and only `title` without a code. Older packages without both fields remain valid.
- Renaming (`learnontheroad-studio retitle`) rewrites the manifest and the cover and re-signs; the course `id` stays the same, so re-importing replaces the course and keeps the progress.

### Original URL and authoring notes (optional, additive)

```json
{ "originalUrl": "https://learn.microsoft.com/de-de/credentials/certifications/ai-business-professional/?practice-assessment-type=certification#certification-prepare-for-the-exam",
  "authoringNotes": "Fokus auf Prüfungsfragen" }
```

- `originalUrl` is the URL entered by the user, unchanged (incl. query and fragment); `source.url` remains the canonical page and still determines the course `id`. Only `https://`, max. 2048 characters. The app offers **Open original** ("Original öffnen") only on the phone, never in Android Auto.
- `authoringNotes` are the user's optional notes for authoring (max. 2000 characters, no markup, no `<<<`/`>>>` delimiters). They serve traceability; the app only displays them.
- Packages without both fields remain valid.

### Chapter and passage provenance (optional, additive)

Chapters and segments may each contain `sourceUrl`: the genuine source page/unit URL,
not an AI-generated link. It must be a plain HTTPS URL with a host, no credentials,
whitespace or markup, and at most 2048 characters. New Studio builds (including
Hermes builds using Studio) attach the crawled unit URL to its chapter and every
timed segment, independently of whether the segment has a visual. Current generation
is one source unit per chapter; package authors combining units can attach the
appropriate distinct source to each segment.

Phone bookmarks resolve the saved timestamp using half-open segment ranges (last
matching segment wins), then legacy segment-linked visual provenance, chapter
provenance, and finally the explicitly labelled original course page. In segment
gaps, only an active cue's genuine visual source or chapter source is used before
the course fallback. Ambiguous visual sources are not guessed. Missing mappings
in older v1 packages remain valid; no URL is invented. External opening is
phone-only and rejects malformed URLs and non-web schemes.

### Narrator voice (optional, informational)

```json
{ "voice": { "gender": "female", "id": "de_DE-kerstin-low", "license": "CC0-1.0", "attribution": "Kerstin (Piper, rhasspy/dataset-voice-kerstin)" } }
```

- Studio records the Piper voice used for the audio. `gender` is `female` or `male`; `id`, `license` and `attribution` describe the voice model.
- The field is informational only; apps ignore it for playback. Packages without it (all packages before voice selection) remain valid.

## `cues.json`

```json
{ "chapters": { "c1": [ { "visualId": "v1", "startMs": 0, "endMs": 14000 } ] } }
```

Cues are **half-open** intervals `[startMs, endMs)`. On overlap, the last cue in sort order wins (sorted by start). Studio generates cues from the segment timestamps of the visuals: a cue spans from the start of the first to the end of the last referenced segment.

## Validation rules (app)

`ManifestParser` and `PackageImporter` reject a package if any of the following rules is violated:

| Rule | Limit |
|---|---|
| `formatVersion` | exactly `1` |
| IDs (course, chapter, segment, visual) | `[A-Za-z0-9_-]{1,64}`, unique; segment IDs unique course-wide |
| Paths | relative, `^[A-Za-z0-9_-]+(/[A-Za-z0-9_.-]+)*\.ext`, no `.`/`..`; audio: `mp3`, images: `png`, `webp`, `jpg` |
| Texts | max. 20,000 characters, **no markup** (`<tag`) |
| URLs (`source.url`, `sourceUrl`) | only `https://` |
| Time ranges | `0 ≤ start < end ≤ durationMs` for segments and cues |
| References | visuals → existing segments; cues → existing chapters and visuals |
| Integrity | every referenced file is listed in `files` and its SHA-256 matches |
| ZIP | only meta files and listed media; ≤ 2,000 entries, ≤ 200 MiB per entry, ≤ 4 MiB per JSON, ≤ 1 GiB in total (counted while extracting) |
| Zip slip | path whitelist plus canonical path check |
| Atomicity | extract into a staging directory; only after successful validation is it moved to the destination (an update replaces the previous state) |

## Signature (from M2)

`signature.ed25519` contains an Ed25519 signature (Base64) over the SHA-256
of the unmodified UTF-8 bytes of `manifest.json`. For signed Studio packages,
`files` also contains the SHA-256 of `cues.json`, so that tampered timestamps
are detected just like tampered media files. The public key
(32 raw bytes, Base64) is transferred via the pairing endpoint pinned by the
QR fingerprint and stored in the app. User imports
require a valid signature from a paired Studio; only the explicitly
trusted bundled sample may be loaded without a signature.

`language` is the BCP 47 language code of the content, e.g. `de-DE` or `en-US`.
The pipeline API accepts `de` or `en` for this.

## Versioning

- If the format changes incompatibly, `formatVersion` is incremented. The app rejects unknown versions.
- Unknown JSON fields are ignored. This allows additive extensions within v1.
- `version` is the content version. A re-import with the same `id` replaces the course; the progress is kept.
