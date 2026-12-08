# Google Play store listing

Reviewed source for the existing Play application `harrybin.carlearn`:

- German: [`play-listings/de-DE.json`](play-listings/de-DE.json)
- English: [`play-listings/en-US.json`](play-listings/en-US.json)

The JSON files are the authoritative title, short description and full description.
LearnOnTheRoad is a **phone-first Android learning app**; **Android Auto is optional**.
The rename preserves the existing Play app and installed users ([ADR 006](adr/006-learnontheroad-rename.md)).

**Not published:** Console is not signed in and the service account lacks listing
rights. After merge and separate authorization, follow the
[listing-only update procedure](release.md#listing-only-metadata-update-after-merge).
The script defaults to an entirely offline dry-run; it never uploads graphics.

Graphics: icon `docs/design/play-icon-512.png`, feature graphic
`docs/design/feature-graphic-1024x500.png`, phone screenshots in `docs/images/`
(`phone-library.png`, `phone-player.png`, `phone-media-controls.png`). Play needs full-screen
phone screenshots, so use the library and player shots there. Android Auto screenshots are
taken with the Desktop Head Unit ([android-auto.md](android-auto.md)).

## de-DE

**App-Name (≤ 30):** LearnOnTheRoad

**Kurzbeschreibung (≤ 80):** Zertifikatswissen als Hörbuch mit Grafiken – am Handy und unterwegs im Auto.

**Vollständige Beschreibung:**

See `fullDescription` in [`de-DE.json`](play-listings/de-DE.json).

## en-US

**App name (≤ 30):** LearnOnTheRoad

**Short description (≤ 80):** Certification prep as audiobooks with visuals – on your phone and on the road.

**Full description:**

See `fullDescription` in [`en-US.json`](play-listings/en-US.json).
