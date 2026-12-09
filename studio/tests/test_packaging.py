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

from learnontheroad_studio.media import ChapterAudio, TimedSegment, Voice, VoiceAudio
from learnontheroad_studio.models import ChapterDraft
from learnontheroad_studio.packaging import build_package, load_or_create_signing_key, public_key_base64

SOURCE = "https://learn.microsoft.com/de-de/training/"


def stub_renderers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("learnontheroad_studio.packaging.render_phone", lambda visual: visual.id.encode())
    monkeypatch.setattr("learnontheroad_studio.packaging.render_drive", lambda visual: visual.id.encode())
    monkeypatch.setattr("learnontheroad_studio.packaging.render_cover", lambda *args: b"cover")


@pytest.mark.parametrize("parallelism", [2, 3, 4, 5])
def test_parallel_media_owns_voices_and_merges_in_source_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, parallelism: int
) -> None:
    stub_renderers(monkeypatch)
    barrier = threading.Barrier(parallelism, timeout=5)
    second_done = threading.Event()
    lock = threading.Lock()
    active = peak = 0
    owners: dict[Voice, int] = {}
    finished: list[str] = []
    events: list[tuple[int, int]] = []
    caller = threading.get_ident()

    def voice(*args: object, **_kwargs: object) -> Voice:
        instance = FakeVoice()
        with lock:
            owners[instance] = threading.get_ident()
        return instance

    def synthesize(engine: Voice, draft: ChapterDraft, **kwargs: object) -> ChapterAudio:
        nonlocal active, peak
        prefix = draft.segments[0].segmentId.split("-")[0]
        with lock:
            assert owners[engine] == threading.get_ident()
            active += 1
            peak = max(peak, active)
        try:
            if int(prefix[1:]) <= parallelism:
                barrier.wait()
            if prefix == "c1":
                assert second_done.wait(timeout=5)
            with lock:
                finished.append(prefix)
            if prefix == "c2":
                second_done.set()
            return ChapterAudio(
                prefix.encode(), [TimedSegment(s.segmentId, s.text, 0, 1000) for s in draft.segments], 1000
            )
        finally:
            with lock:
                active -= 1

    def progress(done: int, total: int) -> None:
        assert threading.get_ident() == caller
        events.append((done, total))

    monkeypatch.setattr("learnontheroad_studio.packaging.load_voice", voice)
    monkeypatch.setattr("learnontheroad_studio.packaging.synthesize_chapter", synthesize)
    chapters = []
    for i in range(7):
        draft = chapter()
        draft.title = f"Kapitel {i}"
        chapters.append((SOURCE + str(i), draft))
    output = tmp_path / "course.clpkg"
    build_package(
        SOURCE,
        "Kurs",
        chapters,
        output,
        Ed25519PrivateKey.generate(),
        model_cache=tmp_path / "voices",
        chapter_parallelism=parallelism,
        progress=progress,
    )
    assert peak == parallelism
    assert len(owners) == parallelism
    assert active == 0
    assert finished.index("c2") < finished.index("c1")
    assert events == [(i, 7) for i in range(1, 8)]
    with zipfile.ZipFile(output) as package:
        manifest = json.loads(package.read("manifest.json"))
        assert [item["title"] for item in manifest["chapters"]] == [draft.title for _, draft in chapters]
        assert [item["sourceUrl"] for item in manifest["visuals"]] == [url for url, _ in chapters]
        assert [item["sourceUrl"] for item in manifest["chapters"]] == [url for url, _ in chapters]
        for item, (url, _) in zip(manifest["chapters"], chapters, strict=True):
            assert item["segments"]
            assert all(segment["sourceUrl"] == url for segment in item["segments"])
        assert list(json.loads(package.read("cues.json"))["chapters"]) == [f"c{i}" for i in range(1, 8)]
        for i in range(1, 8):
            assert package.read(f"chapters/c{i}.mp3") == f"c{i}".encode()


@pytest.mark.parametrize("failure", [False, True])
def test_parallel_media_stops_and_drains_without_publishing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: bool
) -> None:
    stub_renderers(monkeypatch)
    stop = threading.Event()
    barrier = threading.Barrier(2, timeout=5)
    started: set[str] = set()
    drained: set[str] = set()
    lock = threading.Lock()

    def synthesize(engine: Voice, draft: ChapterDraft, *, cancel: threading.Event, **kwargs: object) -> ChapterAudio:
        prefix = draft.segments[0].segmentId.split("-")[0]
        with lock:
            started.add(prefix)
        try:
            barrier.wait()
            if prefix == "c2":
                if failure:
                    raise RuntimeError("Audio failed")
                stop.set()
            assert cancel.wait(timeout=5)
            raise InterruptedError("Package generation cancelled")
        finally:
            with lock:
                drained.add(prefix)

    monkeypatch.setattr("learnontheroad_studio.packaging.load_voice", lambda *_args, **_kwargs: FakeVoice())
    monkeypatch.setattr("learnontheroad_studio.packaging.synthesize_chapter", synthesize)
    output = tmp_path / "course.clpkg"
    output.write_bytes(b"previous")
    with pytest.raises(RuntimeError if failure else InterruptedError, match="Audio failed" if failure else "cancelled"):
        build_package(
            SOURCE,
            "Kurs",
            [(SOURCE, chapter()) for _ in range(5)],
            output,
            Ed25519PrivateKey.generate(),
            model_cache=tmp_path / "voices",
            chapter_parallelism=2,
            cancel=stop,
        )
    assert started == drained == {"c1", "c2"}
    assert output.read_bytes() == b"previous"
    assert not list(tmp_path.glob("*.partial"))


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


def test_passage_without_visual_still_has_original_unit_provenance(tmp_path: Path) -> None:
    draft = chapter()
    draft.visuals[0].segmentIds = ["s1"]
    output = tmp_path / "course.clpkg"
    unit_url = SOURCE + "original-unit/"
    build_package(SOURCE, "Kurs", [(unit_url, draft)], output, Ed25519PrivateKey.generate(), voice=FakeVoice())
    with zipfile.ZipFile(output) as package:
        manifest = json.loads(package.read("manifest.json"))
    saved = manifest["chapters"][0]
    assert saved["sourceUrl"] == unit_url
    assert manifest["visuals"][0]["segmentIds"] == ["c1-s1"]
    assert saved["segments"][1]["id"] == "c1-s2"
    assert saved["segments"][1]["sourceUrl"] == unit_url


@pytest.mark.parametrize("source", ["http://learn.microsoft.com/", "https://evil.example/"])
def test_rejects_bad_source_before_media(tmp_path: Path, source: str) -> None:
    with pytest.raises(ValueError, match="source"):
        build_package(source, "Kurs", [(SOURCE, chapter())], tmp_path / "bad.clpkg", Ed25519PrivateKey.generate())


@pytest.mark.parametrize("unit_url", [SOURCE + "x" * 2048, SOURCE + "a b", SOURCE + "<tag>", SOURCE + "\x01"])
def test_rejects_unimportable_passage_source_before_media(tmp_path: Path, unit_url: str) -> None:
    with pytest.raises(ValueError, match="Unit source"):
        build_package(SOURCE, "Kurs", [(unit_url, chapter())], tmp_path / "bad.clpkg", Ed25519PrivateKey.generate())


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
