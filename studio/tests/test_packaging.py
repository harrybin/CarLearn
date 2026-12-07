import base64
import hashlib
import io
import json
import os
import threading
import zipfile
from pathlib import Path

import numpy as np
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PIL import Image

from carlearn_studio.media import VoiceAudio
from carlearn_studio.models import ChapterDraft
from carlearn_studio.packaging import build_package, load_or_create_signing_key, public_key_base64

SOURCE = "https://learn.microsoft.com/de-de/training/"


class FakeVoice:
    def generate(self, _text: str) -> VoiceAudio:
        return VoiceAudio(np.full(24_000, 0.1, dtype=np.float32), 24_000)


def chapter() -> ChapterDraft:
    return ChapterDraft.model_validate(
        {
            "title": "Grundlagen",
            "segments": [
                {"segmentId": "s1", "text": "Erster Absatz."},
                {"segmentId": "s2", "text": "Zweiter Absatz."},
            ],
            "keyTakeaways": ["Prüfen.", "Verstehen.", "Lernen."],
            "visuals": [
                {
                    "id": "v1",
                    "kind": "takeaway",
                    "title": "Prüfen",
                    "caption": "Immer prüfen.",
                    "drivingText": "Immer prüfen",
                    "segmentIds": ["s2", "s1"],
                }
            ],
        }
    )


def test_package_hashes_signature_cues_and_namespaces(tmp_path: Path) -> None:
    key = Ed25519PrivateKey.generate()
    output = tmp_path / "course.clpkg"
    build_package(
        SOURCE, "Kurs", [(SOURCE + "one", chapter()), (SOURCE + "two", chapter())], output, key, voice=FakeVoice()
    )
    with zipfile.ZipFile(output) as package:
        raw_manifest = package.read("manifest.json")
        manifest = json.loads(raw_manifest)
        signature = base64.b64decode(package.read("signature.ed25519"), validate=True)
        key.public_key().verify(signature, hashlib.sha256(raw_manifest).digest())
        with pytest.raises(InvalidSignature):
            key.public_key().verify(signature, hashlib.sha256(raw_manifest + b" ").digest())
        assert set(package.namelist()) == {"manifest.json", "signature.ed25519", *manifest["files"]}
        assert "cues.json" in manifest["files"]
        for path, digest in manifest["files"].items():
            assert hashlib.sha256(package.read(path)).hexdigest() == digest
        cues = json.loads(package.read("cues.json"))
        for index, item in enumerate(manifest["chapters"], start=1):
            assert item["segments"][0]["id"] == f"c{index}-s1"
            cue = cues["chapters"][item["id"]][0]
            assert cue["startMs"] == item["segments"][0]["startMs"]
            assert cue["endMs"] == item["segments"][-1]["endMs"]
            assert 0 <= cue["startMs"] < cue["endMs"] <= item["durationMs"]
        assert manifest["visuals"][1]["sourceUrl"] == SOURCE + "two"
        assert manifest["cover"] == "visuals/cover.png"
        assert Image.open(io.BytesIO(package.read("visuals/cover.png"))).size == (512, 512)
        assert manifest["source"]["license"] == "CC BY 4.0"
        assert manifest["source"]["attribution"] == "Microsoft Learn"


def test_key_persistence_and_raw_public_key(tmp_path: Path) -> None:
    path = tmp_path / "signing.key"
    first = load_or_create_signing_key(path)
    second = load_or_create_signing_key(path)
    assert public_key_base64(first) == public_key_base64(second)
    assert len(path.read_bytes()) == 32
    assert len(base64.b64decode(public_key_base64(first), validate=True)) == 32
    if os.name != "nt":
        assert path.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("source", ["http://learn.microsoft.com/", "https://evil.example/"])
def test_rejects_bad_source_before_media(tmp_path: Path, source: str) -> None:
    with pytest.raises(ValueError, match="source"):
        build_package(source, "Kurs", [(SOURCE, chapter())], tmp_path / "bad.clpkg", Ed25519PrivateKey.generate())


def test_rejects_unit_source_and_requires_voice(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unit"):
        build_package(
            SOURCE, "Kurs", [("https://evil.example", chapter())], tmp_path / "bad.clpkg", Ed25519PrivateKey.generate()
        )
    with pytest.raises(ValueError, match="model_cache"):
        build_package(SOURCE, "Kurs", [(SOURCE, chapter())], tmp_path / "bad.clpkg", Ed25519PrivateKey.generate())


def test_failed_build_preserves_existing_package(tmp_path: Path) -> None:
    class BrokenVoice:
        def generate(self, _text: str) -> VoiceAudio:
            raise RuntimeError("Voice unavailable")

    output = tmp_path / "existing.clpkg"
    output.write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="Voice unavailable"):
        build_package(SOURCE, "Kurs", [(SOURCE, chapter())], output, Ed25519PrivateKey.generate(), voice=BrokenVoice())
    assert output.read_bytes() == b"previous"
    assert not list(tmp_path.glob("*.partial"))


def test_english_package_and_progress(tmp_path: Path) -> None:
    events: list[tuple[int, int]] = []
    output = tmp_path / "english.clpkg"
    build_package(
        SOURCE,
        "Course",
        [(SOURCE, chapter())],
        output,
        Ed25519PrivateKey.generate(),
        voice=FakeVoice(),
        language="en",
        progress=lambda done, total: events.append((done, total)),
    )
    with zipfile.ZipFile(output) as package:
        manifest = json.loads(package.read("manifest.json"))
    assert manifest["language"] == "en-US"
    assert manifest["subtitle"] == "Microsoft Learn · Audio course"
    assert events == [(1, 1)]


def test_cancelled_package_is_not_published(tmp_path: Path) -> None:
    cancel = threading.Event()
    output = tmp_path / "cancelled.clpkg"
    with pytest.raises(InterruptedError, match="cancelled"):
        build_package(
            SOURCE,
            "Course",
            [(SOURCE, chapter())],
            output,
            Ed25519PrivateKey.generate(),
            voice=FakeVoice(),
            cancel=cancel,
            progress=lambda _done, _total: cancel.set(),
        )
    assert not output.exists()
    assert not list(tmp_path.glob("*.partial"))


def test_full_55_unit_course_passes_input_validation(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="model_cache"):
        build_package(
            SOURCE,
            "AB-730",
            [(SOURCE, chapter()) for _ in range(55)],
            tmp_path / "full.clpkg",
            Ed25519PrivateKey.generate(),
        )
