import hashlib
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import next_version  # noqa: E402
import play_publish  # noqa: E402
import collect_artifacts  # noqa: E402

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
    def test_wrong_upload_key_explains_console_reset(self) -> None:
        message = play_publish.api_error_message(
            400, b'{"error":{"message":"Your Android App Bundle is signed with the wrong key."}}'
        )
        self.assertIn("upload-key reset", message)
        self.assertIn("wait until Google accepts", message)

    def test_other_api_errors_remain_explicit(self) -> None:
        message = play_publish.api_error_message(403, b'{"error":{"message":"Permission denied"}}')
        self.assertIn("HTTP 403", message)
        self.assertIn("Permission denied", message)
        self.assertNotIn("upload-key reset", message)
        self.assertIn("HTTP 502", play_publish.api_error_message(502, b"not json"))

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


class CollectArtifactsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "artifacts"
        self.dest = Path(self.temp.name) / "dist"
        self.names = [
            "LearnOnTheRoad-0.1.1.aab", "LearnOnTheRoad-0.1.1.apk",
            "LearnOnTheRoad-0.1.1-mapping.txt", "LearnOnTheRoad-0.1.1-upload-certificate.pem",
            "learnontheroad_studio.exe", "LearnOnTheRoad-Studio.exe",
            "LearnOnTheRoad-Studio-windows-x64.zip", "learnontheroad-hermes-plugin.tar.gz",
            "learnontheroad_studio-0.2.0-py3-none-any.whl", "learnontheroad_studio-0.2.0.tar.gz",
            "learnontheroad-hermes-install.sh", "learnontheroad_studio-constraints.txt",
            "LearnOnTheRoad-Studio-Setup-0.1.1-windows-x64.exe",
            "LearnOnTheRoad-Studio-windows-arm64.zip", "LearnOnTheRoad-Studio-Setup-0.1.1-windows-arm64.exe",
            "LearnOnTheRoadStudio-0.1.1-win-x64-full.nupkg", "releases.win-x64.json",
            "LearnOnTheRoadStudio-0.1.1-win-arm64-full.nupkg", "releases.win-arm64.json",
        ]
        self.released = sorted(self.names)
        self.public_dir = Path(self.temp.name) / "public"
        self.public = sorted([
            "LearnOnTheRoad-0.1.1.apk", "LearnOnTheRoad-Studio-Setup-0.1.1-windows-arm64.exe",
            "LearnOnTheRoad-Studio-Setup-0.1.1-windows-x64.exe", "learnontheroad-hermes-plugin-0.1.1.tar.gz",
            "LearnOnTheRoadStudio-0.1.1-win-x64-full.nupkg", "releases.win-x64.json",
            "LearnOnTheRoadStudio-0.1.1-win-arm64-full.nupkg", "releases.win-arm64.json",
        ])
        for index, name in enumerate(self.names):
            folder = self.source / str(index)
            folder.mkdir(parents=True)
            (folder / name).write_bytes(name.encode())
        plugin = Path(self.temp.name) / "carlearn"
        plugin.mkdir()
        (plugin / "plugin.yaml").write_text("name: carlearn\n")
        with tarfile.open(self.source / "7" / self.names[7], "w:gz") as archive:
            archive.add(plugin, arcname="carlearn")
        (self.source / "SHA256SUMS.txt").write_text("old product checksum")

    def test_flatten_all_products_and_hash_actual_bytes(self) -> None:
        self.assertEqual(collect_artifacts.collect(self.source, self.dest, "0.1.1"), self.released)
        checksums = (self.dest / "SHA256SUMS.txt").read_text().splitlines()
        self.assertEqual(len(checksums), len(self.released))
        for line in checksums:
            digest, name = line.split("  ")
            self.assertEqual(digest, hashlib.sha256((self.dest / name).read_bytes()).hexdigest())

    def test_offline_cli_dry_run_collects_every_product(self) -> None:
        result = subprocess.run(
            [sys.executable, str(Path(collect_artifacts.__file__)), "--source", str(self.source),
             "--dest", str(self.dest), "--public", str(self.public_dir), "--version", "0.1.1"],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(result.stdout.splitlines(), [*self.released, *(f"public: {n}" for n in self.public)])
        self.assertEqual(len(list(self.dest.iterdir())), len(self.released) + 1)

    def test_public_release_contains_only_end_user_downloads(self) -> None:
        collect_artifacts.collect(self.source, self.dest, "0.1.1")
        self.assertEqual(collect_artifacts.select_public(self.dest, self.public_dir, "0.1.1"), self.public)
        self.assertEqual(sorted(p.name for p in self.public_dir.iterdir()), sorted([*self.public, "SHA256SUMS.txt"]))
        checksums = (self.public_dir / "SHA256SUMS.txt").read_text().splitlines()
        self.assertEqual([line.split("  ")[1] for line in checksums], self.public)
        for line in checksums:
            digest, name = line.split("  ")
            self.assertEqual(digest, hashlib.sha256((self.public_dir / name).read_bytes()).hexdigest())

    def test_hermes_bundle_has_everything_the_installer_needs(self) -> None:
        collect_artifacts.collect(self.source, self.dest, "0.1.1")
        collect_artifacts.select_public(self.dest, self.public_dir, "0.1.1")
        with tarfile.open(self.public_dir / "learnontheroad-hermes-plugin-0.1.1.tar.gz") as bundle:
            members = {m.name: m for m in bundle.getmembers()}
            self.assertEqual(
                sorted(members),
                ["carlearn/plugin.yaml", "install.sh", "learnontheroad_studio-0.2.0-py3-none-any.whl",
                 "learnontheroad_studio-constraints.txt"],
            )
            self.assertEqual(members["install.sh"].mode, 0o755)
            installer = bundle.extractfile("install.sh")
            assert installer is not None
            self.assertEqual(installer.read(), b"learnontheroad-hermes-install.sh")

    def test_hermes_bundle_rejects_paths_outside_plugin(self) -> None:
        collect_artifacts.collect(self.source, self.dest, "0.1.1")
        with tarfile.open(self.dest / "learnontheroad-hermes-plugin.tar.gz", "w:gz") as archive:
            archive.add(__file__, arcname="../evil.py")
        with self.assertRaisesRegex(SystemExit, "unexpected path"):
            collect_artifacts.select_public(self.dest, self.public_dir, "0.1.1")
    def test_missing_hermes_installer_is_rejected(self) -> None:
        (self.source / "10" / self.names[10]).unlink()
        with self.assertRaisesRegex(SystemExit, "learnontheroad-hermes-install.sh"):
            collect_artifacts.collect(self.source, self.dest, "0.1.1")

    def test_partial_build_is_rejected_before_writing(self) -> None:
        (self.source / "1" / self.names[1]).unlink()
        with self.assertRaisesRegex(SystemExit, "missing release artifacts"):
            collect_artifacts.collect(self.source, self.dest, "0.1.1")
        self.assertFalse(self.dest.exists())

    def test_setup_names_must_carry_the_release_version(self) -> None:
        for stale in ("LearnOnTheRoad-Studio-Setup-windows-x64.exe", "LearnOnTheRoad-Studio-Setup-0.1.0-windows-x64.exe"):
            setup = next(self.source.rglob("LearnOnTheRoad-Studio-Setup-0.1.1-windows-x64.exe"))
            renamed = setup.rename(setup.with_name(stale))
            with self.assertRaisesRegex(SystemExit, f"unexpected release artifact: {stale}"):
                collect_artifacts.collect(self.source, self.dest, "0.1.1")
            self.assertFalse(self.dest.exists())
            renamed.rename(setup)

    def test_portable_zip_cannot_replace_missing_setup(self) -> None:
        for arch in ("x64", "arm64"):
            setup = next(self.source.rglob(f"LearnOnTheRoad-Studio-Setup-0.1.1-windows-{arch}.exe"))
            data = setup.read_bytes()
            setup.unlink()
            with self.assertRaisesRegex(SystemExit, f"missing release artifacts: LearnOnTheRoad-Studio-Setup-0.1.1-windows-{arch}"):
                collect_artifacts.collect(self.source, self.dest, "0.1.1")
            self.assertFalse(self.dest.exists())
            setup.write_bytes(data)

    def test_velopack_update_package_and_feed_are_required_per_architecture(self) -> None:
        for name in ("LearnOnTheRoadStudio-0.1.1-win-arm64-full.nupkg", "releases.win-x64.json"):
            item = next(self.source.rglob(name))
            data = item.read_bytes()
            item.unlink()
            with self.assertRaisesRegex(SystemExit, f"missing release artifacts: {name}"):
                collect_artifacts.collect(self.source, self.dest, "0.1.1")
            item.write_bytes(data)
        stale = next(self.source.rglob("LearnOnTheRoadStudio-0.1.1-win-x64-full.nupkg"))
        stale.rename(stale.with_name("LearnOnTheRoadStudio-0.1.0-win-x64-full.nupkg"))
        with self.assertRaisesRegex(SystemExit, "unexpected release artifact"):
            collect_artifacts.collect(self.source, self.dest, "0.1.1")

    def test_missing_wheel_is_rejected(self) -> None:
        (self.source / "8" / self.names[8]).unlink()
        with self.assertRaisesRegex(SystemExit, "exactly one Studio .whl"):
            collect_artifacts.collect(self.source, self.dest, "0.1.1")

    def test_duplicate_artifact_is_rejected(self) -> None:
        (self.source / self.names[0]).write_bytes(b"duplicate")
        with self.assertRaisesRegex(SystemExit, "duplicate release artifact"):
            collect_artifacts.collect(self.source, self.dest, "0.1.1")

    def test_empty_and_unexpected_artifacts_are_rejected(self) -> None:
        (self.source / "0" / self.names[0]).write_bytes(b"")
        with self.assertRaisesRegex(SystemExit, "empty or symlink"):
            collect_artifacts.collect(self.source, self.dest, "0.1.1")
        (self.source / "0" / self.names[0]).write_bytes(b"restored")
        (self.source / "secret.p12").write_bytes(b"not a release artifact")
        with self.assertRaisesRegex(SystemExit, "unexpected release artifact"):
            collect_artifacts.collect(self.source, self.dest, "0.1.1")


if __name__ == "__main__":
    unittest.main()
