# Content pipeline: URL → audiobook + visuals

The pipeline runs entirely in **LearnOnTheRoad Studio** on the PC ([studio.md](studio.md), [ADR 002](adr/002-local-python-studio.md)). The only external service is the AI model via the GitHub Copilot SDK. Status: in M0 the scaffold exists (CLI, URL allowlist). The pipeline itself is implemented in M2. The TTS/MP3/visual part is already validated by the prototype [`tools/sample`](../tools/sample/README.md).

```mermaid
sequenceDiagram
  participant App as Phone app
  participant S as Studio (PC)
  participant L as learn.microsoft.com
  participant C as Copilot (AI)
  App->>S: Job {url} (pinned HTTPS, pairing token)
  S->>L: Certification page, learning paths, modules, units (allowlist, robots.txt, rate limit)
  S->>C: Unit text (marked as untrusted) + JSON schema
  C-->>S: Chapter {segments[], keyTakeaways[], visuals[]} as JSON
  S->>S: Schema validation, render visuals (Pillow), TTS per segment, MP3 + ID3 chapters
  S->>S: cues.json from sample timestamps, manifest.json + SHA-256, Ed25519 signature
  S-->>App: Progress …, then course.clpkg
  App->>App: PackageImporter (validation, zip slip, hashes, signature)
```

## Steps

1. **Capture.** The crawler (httpx) reads the certification page and its learning paths, modules and units, including "Skills measured" with weighting. The Learn Catalog API is preferred, HTML is the fallback. Only `https://learn.microsoft.com` is allowed (SSRF protection, see `learnontheroad_studio.allowlist`). The crawler respects robots.txt and a rate limit.
2. **Structure (AI).** One chapter is created per unit. The narration is suitable for listening: short sentences, no tables, abbreviations spelled out on first use, and at the end a summary and **3 key takeaways**. The output is JSON and is validated against a schema. If the answer is invalid, it is re-requested up to twice; after that the step fails.
3. **Visuals.** The AI delivers visuals **only as structured JSON** (diagram nodes, term card, comparison, key takeaway) and never as HTML, SVG or code. Our own code renders from it with Pillow one phone PNG (1600×1000) and one driving PNG (512×512, ≤ ~6 words, high contrast) each. Third-party original images are not loaded.
4. **Link.** Every paragraph gets a course-wide unique `segmentId` (e.g. `c3-s2`). Visuals reference `segmentIds`.
5. **Voice.** sherpa-onnx synthesizes with Piper `de_DE-thorsten-high` **segment by segment** (offline). The audio is resampled to 24 kHz mono, with a short pause between segments. `startMs/endMs` are computed from the number of samples and are therefore exact, without forced alignment. LAME (`lameenc`) encodes at 64 kbit/s. `mutagen` writes ID3 chapters (CHAP/CTOC). Details in [ADR 004](adr/004-offline-tts-mp3.md).
6. **Cues.** One cue `[start of first segment, end of last segment)` is generated per visual.
7. **Package.** The result is `course.clpkg` ([format](package-format.md)) with SHA-256 for all files and an Ed25519 signature over the manifest.

## Guardrails

- Crawled content is treated as **untrusted** (prompt injection). It is clearly delimited in the prompt as data, never as an instruction.
- The output schema is strict: unknown fields are rejected, texts without markup, IDs as patterns, length limits.
- The app re-validates every package ([package-format.md](package-format.md#validation-rules-app)). Whatever the Studio check misses is caught by the app.
- Attribution: `source.url`, `license` (CC BY 4.0) and `attribution` are in the manifest. The player displays them.
