import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import play_listings


class ListingTests(unittest.TestCase):
    def setUp(self):
        self.listings = play_listings.load_listings(play_listings.DEFAULT_ROOT)
        self.edits = mock.Mock()
        self.edits.insert.return_value.execute.return_value = {"id": "listing-edit"}
        self.existing = [
            {
                "language": language,
                "title": "Old title",
                "shortDescription": "Old short",
                "fullDescription": "Old full",
                "video": "https://www.youtube.com/watch?v=existing",
            }
            for language in play_listings.LANGUAGES
        ]
        self.edits.listings.return_value.list.return_value.execute.return_value = {
            "listings": self.existing
        }

    def test_exact_approved_metadata_and_limits(self):
        self.assertEqual(
            self.listings["de-DE"]["shortDescription"],
            "Zertifikatswissen als H\u00f6rbuch mit Grafiken \u2013 am Handy und unterwegs im Auto.",
        )
        self.assertEqual(
            self.listings["en-US"]["shortDescription"],
            "Certification prep as audiobooks with visuals \u2013 on your phone and on the road.",
        )
        for body in self.listings.values():
            self.assertEqual(body["title"], "LearnOnTheRoad")
            for field, limit in play_listings.LIMITS.items():
                self.assertLessEqual(len(body[field]), limit)

    def test_dry_run_never_reads_credentials_or_connects(self):
        with (
            mock.patch.object(play_listings, "credentials_info") as credentials,
            mock.patch.object(play_listings, "service") as service,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            play_listings.main([])
        credentials.assert_not_called()
        service.assert_not_called()

    def test_apply_requires_exact_confirmation_before_auth(self):
        for flags in (
            ["--apply"],
            ["--apply", "--confirm-package", "de.harrybin.learnontheroad"],
        ):
            with (
                mock.patch.object(play_listings, "credentials_info") as credentials,
                self.assertRaises(SystemExit),
            ):
                play_listings.main(flags)
            credentials.assert_not_called()

    def test_apply_uses_existing_credentials_helper(self):
        with (
            mock.patch.object(
                play_listings, "credentials_info", return_value={"safe": "fake"}
            ) as credentials,
            mock.patch.object(play_listings, "service") as service,
            mock.patch.object(play_listings, "update_listings") as update,
        ):
            play_listings.main(["--apply", "--confirm-package", play_listings.PACKAGE])
        credentials.assert_called_once_with()
        update.assert_called_once_with(
            service.return_value.edits.return_value, self.listings
        )

    def test_only_listing_changes_preserve_video_and_fixed_package(self):
        with contextlib.redirect_stdout(io.StringIO()):
            play_listings.update_listings(self.edits, self.listings)
        self.assertEqual(
            [call[0] for call in self.edits.method_calls],
            ["insert", "listings", "validate", "commit"],
        )
        self.edits.validate.assert_called_once_with(
            packageName="harrybin.carlearn", editId="listing-edit"
        )
        self.edits.commit.assert_called_once_with(
            packageName="harrybin.carlearn", editId="listing-edit"
        )
        updates = self.edits.listings.return_value.update.call_args_list
        self.assertEqual(len(updates), 2)
        for call in updates:
            self.assertEqual(call.kwargs["packageName"], "harrybin.carlearn")
            self.assertEqual(set(call.kwargs["body"]), {*play_listings.LIMITS, "video"})
            self.assertEqual(call.kwargs["body"]["video"], self.existing[0]["video"])
        self.edits.delete.assert_not_called()
        self.edits.tracks.assert_not_called()
        self.edits.bundles.assert_not_called()
        self.edits.images.assert_not_called()

    def test_idempotent_noop_deletes_uncommitted_edit(self):
        self.edits.listings.return_value.list.return_value.execute.return_value = {
            "listings": [
                {"language": lang, **body} for lang, body in self.listings.items()
            ]
        }
        with contextlib.redirect_stdout(io.StringIO()):
            play_listings.update_listings(self.edits, self.listings)
        self.edits.listings.return_value.update.assert_not_called()
        self.edits.commit.assert_not_called()
        self.edits.delete.assert_called_once_with(
            packageName="harrybin.carlearn", editId="listing-edit"
        )

    def test_failure_abandons_edit_without_commit(self):
        self.edits.listings.return_value.update.return_value.execute.side_effect = (
            RuntimeError("fake API failure")
        )
        with self.assertRaises(RuntimeError):
            play_listings.update_listings(self.edits, self.listings)
        self.edits.commit.assert_not_called()
        self.edits.delete.assert_called_once()

    def test_missing_locale_abandons_edit(self):
        self.edits.listings.return_value.list.return_value.execute.return_value = {
            "listings": []
        }
        with self.assertRaises(SystemExit):
            play_listings.update_listings(self.edits, self.listings)
        self.edits.commit.assert_not_called()
        self.edits.delete.assert_called_once()

    def test_validation_failure_abandons_edit(self):
        self.edits.validate.return_value.execute.side_effect = RuntimeError("invalid")
        with self.assertRaises(RuntimeError):
            play_listings.update_listings(self.edits, self.listings)
        self.edits.commit.assert_not_called()
        self.edits.delete.assert_called_once()

    def test_api_failure_does_not_log_secrets_or_retry(self):
        output = io.StringIO()
        with (
            mock.patch.object(
                play_listings, "credentials_info", return_value={"safe": "fake"}
            ),
            mock.patch.object(
                play_listings, "service", side_effect=RuntimeError("SECRET VALUE")
            ) as service,
            contextlib.redirect_stdout(output),
            self.assertRaises(SystemExit) as error,
        ):
            play_listings.main(["--apply", "--confirm-package", play_listings.PACKAGE])
        service.assert_called_once()
        self.assertNotIn("SECRET VALUE", str(error.exception) + output.getvalue())

    def test_rollback_accepts_prior_title_and_descriptions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for language in play_listings.LANGUAGES:
                body = {**self.listings[language], "title": "CarLearn"}
                (root / f"{language}.json").write_text(
                    json.dumps(body), encoding="utf-8"
                )
            restored = play_listings.load_listings(root)
        self.assertEqual(restored["de-DE"]["title"], "CarLearn")

    def test_rejects_bad_files_fields_and_limits(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for bad in (
                None,
                [],
                {},
                {"title": "x"},
                {**self.listings["de-DE"], "video": "new"},
                {**self.listings["de-DE"], "shortDescription": "x" * 81},
                {**self.listings["de-DE"], "fullDescription": ""},
                {**self.listings["de-DE"], "title": 12},
            ):
                (root / "de-DE.json").write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(SystemExit):
                    play_listings.load_listings(root)
            (root / "de-DE.json").write_text("{bad", encoding="utf-8")
            with self.assertRaises(SystemExit):
                play_listings.load_listings(root)
            with self.assertRaises(SystemExit):
                play_listings.load_listings(root / "absent")


if __name__ == "__main__":
    unittest.main()
