# ADR 003 – Visuals in the car as changing media session artwork

- Status: Accepted
- Date: 2026-12-06

## Context

Android Auto does not allow media apps to have freely designed screens. Android Auto renders the UI (browse list, Now Playing) itself. At the same time, learners should see a visualization matching the spoken passage. The Driver Distraction Guidelines prohibit long texts and complex graphics while driving.

## Decision

- Every visualization has two representations:
  - **Driving visual** (`drivingImage`): square, high contrast (ink `#0C0E16`, light text, blue accent `#27BBED`), large font, **at most ~6 words**, no diagram details.
  - **Full screen** (`image`): complete diagram, table or term card – only on the phone or when parked.
- In the car, the **artwork of the Media3 session** is replaced when the active cue changes (`MediaMetadata.artworkUri` via a read-only `ContentProvider`). Title/subtitle show chapter and course.
- Without an active cue, the artwork shows the course cover.

## Consequences

- The cue change triggers a `replaceMediaItem` with new metadata; audio playback is not interrupted.
- Studio has to generate both PNGs per visual; the package format contains both paths.
- Full diagrams in the car would be a review risk and are deliberately not offered.
