# ADR 006: Rename CarLearn to LearnOnTheRoad

- Status: Accepted
- Date: 2026-12-08

## Context

The app is for certification learning on an Android phone first. Android Auto
is an optional playback surface, not a prerequisite. The CarLearn name
overemphasized the car. The user's final explicit decision replaces the previous
steering-wheel motif with a book and blue audio wave.

## Decision

- Use **LearnOnTheRoad** and repository `harrybin/LearnOnTheRoad`.
- Use an open book with a blue audio wave everywhere, retaining the grey disc,
  blue/grey/black palette and `#27BBED` accent. This final user decision
  supersedes the earlier instruction to preserve the steering-wheel motif.
- Keep the area outside the disc transparent, including the Play 512 PNG.
  Play transparency is an explicit user choice despite the usual full-bleed
  recommendation. Android adaptive icons are the platform exception: their
  background remains platform-controlled and opaque, while the foreground is
  transparent outside the disc.
- Use Kotlin namespace `de.harrybin.learnontheroad` and `LearnOnTheRoad*`
  application/graph/playback classes.
- Use Python modules `learnontheroad_studio` and `learnontheroad_desktop`,
  commands `learnontheroad-studio` and `learnontheroad-desktop`, and new artifact
  names. Preserve documented legacy entry points where compatibility requires.
- Keep existing ADRs unchanged as historical decisions, including both ADR 005
  records. This ADR records the current naming exceptions.

## Compatibility exceptions and rationale

Branding is not a data, protocol or signing migration:

| Retained identity | Rationale |
| --- | --- |
| Play applicationId `harrybin.carlearn` and existing `.debug` suffix | A new applicationId would be a different app, losing the normal update path and isolated app data |
| Existing upload/signing keys, Android Keystore aliases and GitHub secret names | Preserve installed-app updates, encrypted credentials and CI configuration |
| `.clpkg`, package MIME types, schema versions, course IDs and signatures | Existing packages must still import without conversion or loss of progress |
| `carlearn://pair`, pairing payload fields, pinned certificates and keys | Existing QR codes, trust and paired installations must remain valid |
| Media action strings `de.harrybin.carlearn.*` | Existing controllers still send these wire identifiers |
| Legacy `de.harrybin.carlearn.StudioWorker` mapping | Queued WorkManager jobs must survive the Kotlin namespace change |
| Local app preferences/data paths, `%LOCALAPPDATA%\carlearn`, `%LOCALAPPDATA%\CarLearnStudio`, credential-vault identities | Avoid creating an empty library, losing voices/caches or orphaning stored credentials |
| `CARLEARN_*` environment fallbacks | Existing installations and automation keep working; Android workflows prefer `LEARNONTHEROAD_*` |
| Hermes plugin loader `carlearn`, `carlearn_*` tools, `/api/plugins/carlearn`, config/env/storage names and `.carlearn-workdir` | Existing hosts, bookmarks, mounts and clients must continue to work |

Hermes prefers the renamed Studio module/tool installation and retains legacy
`carlearn_studio`/`carlearn-studio` fallback support. Existing NAS mounts do not
need renaming. Host examples are generic Hermes/Docker hosts, not tied to one
hardware platform.

## Consequences and release boundary

Docs and store text lead with phone learning; Android Auto remains optional.
Existing Play listings are **not changed by a source merge**.
The [listing metadata](../store-listing.md) and
[explicit listing-only update procedure](../release.md#listing-only-metadata-update-after-merge)
must be reviewed after merge and separately authorized. No live Play changes
were authorized for this rename: the Console is not signed in and the service
account currently lacks listing-management rights.

Reverting repository text does not revert a Play listing. To roll back a listing,
use `--listings-dir` with the prior reviewed metadata files and repeat the same
authorized listing-only operation. No track rollout or binary upload belongs
in that step.
