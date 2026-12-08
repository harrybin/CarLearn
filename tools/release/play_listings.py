"""Dry-run or explicitly apply ONLY Play listing titles and descriptions.

No tracks, bundles, images, release notes, or app details are changed.
Run after merge and only with separate authorization; see docs/release.md.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from play_publish import PublishError, credentials_info, service

PACKAGE = "harrybin.carlearn"
LANGUAGES = ("de-DE", "en-US")
LIMITS = {"title": 30, "shortDescription": 80, "fullDescription": 4000}
DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "docs" / "play-listings"


def load_listings(root: Path) -> dict[str, dict[str, str]]:
    listings = {}
    for language in LANGUAGES:
        path = root / f"{language}.json"
        try:
            body = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise PublishError(f"Cannot read valid listing JSON: {path}") from None
        if not isinstance(body, dict) or set(body) != set(LIMITS):
            raise PublishError(
                f"{language}: only title, shortDescription and fullDescription are allowed"
            )
        for field, limit in LIMITS.items():
            text = body[field]
            if not isinstance(text, str) or not text.strip() or len(text) > limit:
                raise PublishError(
                    f"{language}: {field} must contain 1-{limit} characters"
                )
        listings[language] = body
    return listings


def update_listings(edits: Any, listings: dict[str, dict[str, str]]) -> None:
    """Use a fresh edit so commit cannot include somebody else's pending changes."""
    edit_id = edits.insert(packageName=PACKAGE, body={}).execute()["id"]
    committed = False
    try:
        resource = edits.listings()
        current = resource.list(packageName=PACKAGE, editId=edit_id).execute()
        existing = {item["language"]: item for item in current.get("listings", [])}
        changed = False
        for language, desired in listings.items():
            previous = existing.get(language)
            # Missing locale creation is intentionally not part of this metadata update.
            if previous is None:
                raise PublishError(
                    f"{language}: create the locale manually in Play Console first"
                )
            if all(previous.get(field) == text for field, text in desired.items()):
                continue
            # edits.listings.update replaces a listing: preserve its video field, if any.
            body = dict(desired)
            if "video" in previous:
                body["video"] = previous["video"]
            resource.update(
                packageName=PACKAGE, editId=edit_id, language=language, body=body
            ).execute()
            changed = True
        if changed:
            edits.validate(packageName=PACKAGE, editId=edit_id).execute()
            edits.commit(packageName=PACKAGE, editId=edit_id).execute()
            committed = True
            print(
                "Listing title/descriptions committed; no binary, track or image changes."
            )
        else:
            print("Listings already match; nothing committed.")
    finally:
        if not committed:
            edits.delete(packageName=PACKAGE, editId=edit_id).execute()


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--listings-dir", type=Path, default=DEFAULT_ROOT)
    p.add_argument(
        "--apply", action="store_true", help="LIVE: requires authorization after merge"
    )
    p.add_argument("--confirm-package", help=f"With --apply, must equal {PACKAGE}")
    return p


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    if args.apply and args.confirm_package != PACKAGE:
        raise PublishError(f"--apply requires --confirm-package {PACKAGE}")
    listings = load_listings(args.listings_dir)
    if not args.apply:
        # Deliberately no credential read, client construction or API request.
        print(
            json.dumps(
                {"dry_run": True, "package": PACKAGE, "listings": listings},
                indent=2,
                ensure_ascii=True,
            )
        )
        return
    try:
        update_listings(service(credentials_info()).edits(), listings)
    except PublishError:
        raise
    except Exception:  # noqa: BLE001 - CLI boundary must redact SDK/auth exception details.
        # Do not log request/credential objects or service account contents.
        raise PublishError(
            "Play listing update failed; check permissions and Console state. No automatic retry."
        ) from None


if __name__ == "__main__":
    main()
