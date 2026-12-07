import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import next_version  # noqa: E402
import play_publish  # noqa: E402

EXISTING_TAGS = ["v0.1.0-beta.1", "v0.1.0-beta.2", "v0.1.0-beta.2-pre", "studio-v0.1.0", "vfoo"]


class NextVersionTest(unittest.TestCase):
    def test_first_release_after_beta_tags_is_patch_of_base(self) -> None:
        out = next_version.outputs(EXISTING_TAGS, "patch")
        self.assertEqual(out, {"version": "0.1.1", "tag": "v0.1.1", "version_code": "10100"})

    def test_codes_exceed_first_manual_upload(self) -> None:
        self.assertGreater(int(next_version.outputs([], "patch")["version_code"]), 5)

    def test_bumps_from_highest_tag(self) -> None:
        tags = ["v0.1.9", "v0.2.0", "v0.1.10"]
        self.assertEqual(next_version.outputs(tags, "patch")["version"], "0.2.1")
        self.assertEqual(next_version.outputs(tags, "minor")["version"], "0.3.0")
        self.assertEqual(next_version.outputs(tags, "major")["version"], "1.0.0")

    def test_codes_grow_monotonically(self) -> None:
        versions = [(0, 1, 1), (0, 1, 99), (0, 2, 0), (1, 0, 0)]
        codes = [next_version.version_code(v) for v in versions]
        self.assertEqual(codes, sorted(codes))

    def test_rejects_unknown_bump_and_range(self) -> None:
        with self.assertRaises(SystemExit):
            next_version.bump((0, 1, 0), "build")
        with self.assertRaises(SystemExit):
            next_version.version_code((0, 100, 0))
        with self.assertRaises(SystemExit):
            next_version.version_code((0, 0, 0))


class FakeCall:
    def __init__(self, log: list, name: str, result: dict) -> None:
        self.log, self.name, self.result = log, name, result

    def __call__(self, **kwargs):
        self.log.append((self.name, kwargs))
        return self

    def execute(self) -> dict:
        return self.result


class FakeEdits:
    def __init__(self, uploaded_code: int = 10100) -> None:
        self.log: list = []
        self.uploaded_code = uploaded_code

    def insert(self, **kwargs):
        return FakeCall(self.log, "insert", {"id": "edit-1"})(**kwargs)

    def bundles(self):
        return mock.Mock(upload=FakeCall(self.log, "bundle", {"versionCode": self.uploaded_code}))

    def deobfuscationfiles(self):
        return mock.Mock(upload=FakeCall(self.log, "mapping", {}))

    def tracks(self):
        return mock.Mock(update=FakeCall(self.log, "track", {}))

    def commit(self, **kwargs):
        return FakeCall(self.log, "commit", {})(**kwargs)


def args(*extra: str):
    return play_publish.parser().parse_args(["--package", "harrybin.carlearn", "--name", "0.1.1", *extra])


class PlayPublishTest(unittest.TestCase):
    def test_missing_secret_fails_loudly(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            play_publish.credentials_info({})
        self.assertIn("PLAY_SERVICE_ACCOUNT_JSON is not set", str(ctx.exception))

    def test_rejects_non_service_account_json(self) -> None:
        for raw in ["{not json", '{"type": "authorized_user"}', "[]"]:
            with self.assertRaises(SystemExit):
                play_publish.credentials_info({"PLAY_SERVICE_ACCOUNT_JSON": raw})

    def test_accepts_service_account(self) -> None:
        raw = '{"type": "service_account", "client_email": "a@b.iam.gserviceaccount.com"}'
        self.assertEqual(play_publish.credentials_info({"PLAY_SERVICE_ACCOUNT_JSON": raw})["type"], "service_account")

    def test_release_notes_limits_and_languages(self) -> None:
        self.assertEqual(play_publish.release_notes("  ", ["en-US"]), [])
        notes = play_publish.release_notes("Neu", ["de-DE", "en-US"])
        self.assertEqual([n["language"] for n in notes], ["de-DE", "en-US"])
        with self.assertRaises(SystemExit):
            play_publish.release_notes("x" * 501, ["en-US"])

    def test_upload_releases_uploaded_code_on_track(self) -> None:
        edits = FakeEdits()
        a = args("upload", "--track", "internal", "--bundle", "app.aab", "--mapping", __file__,
                 "--expected-code", "10100", "--notes", "Neu", "--notes-languages", "de-DE,en-US")
        with mock.patch.object(play_publish, "media", side_effect=lambda p: p):
            self.assertEqual(play_publish.publish(a, edits), 10100)
        names = [name for name, _ in edits.log]
        self.assertEqual(names, ["insert", "bundle", "mapping", "track", "commit"])
        body = edits.log[3][1]["body"]
        self.assertEqual(body["track"], "internal")
        self.assertEqual(body["releases"][0]["versionCodes"], ["10100"])
        self.assertEqual(body["releases"][0]["status"], "completed")
        self.assertEqual(len(body["releases"][0]["releaseNotes"]), 2)

    def test_upload_fails_on_unexpected_code(self) -> None:
        a = args("upload", "--track", "internal", "--bundle", "app.aab", "--expected-code", "10100")
        with mock.patch.object(play_publish, "media", side_effect=lambda p: p), self.assertRaises(SystemExit):
            play_publish.publish(a, FakeEdits(uploaded_code=6))

    def test_promote_reuses_code_without_upload(self) -> None:
        edits = FakeEdits()
        play_publish.publish(args("promote", "--track", "production", "--code", "10100", "--status", "draft"), edits)
        names = [name for name, _ in edits.log]
        self.assertEqual(names, ["insert", "track", "commit"])
        release = edits.log[1][1]["body"]["releases"][0]
        self.assertEqual((release["versionCodes"], release["status"]), (["10100"], "draft"))
        self.assertNotIn("releaseNotes", release)

    def test_promote_requires_code(self) -> None:
        with self.assertRaises(SystemExit):
            play_publish.publish(args("promote", "--track", "production"), FakeEdits())


if __name__ == "__main__":
    unittest.main()
