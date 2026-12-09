import asyncio
import json
import threading
import zipfile
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar, cast
from unittest.mock import Mock

import numpy as np
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from learnontheroad_studio.crawler import CourseSource, UnitSource
from learnontheroad_studio.media import VoiceAudio
from learnontheroad_studio.messages import MESSAGES, resolve_ui_language
from learnontheroad_studio.models import ChapterDraft
from learnontheroad_studio.packaging import build_package as package_media
from learnontheroad_studio.packaging import retitle_package as retitle_core
from learnontheroad_studio.pipeline import ProgressEvent, build_package, display_title, retitle_package

URL = "https://learn.microsoft.com/de-de/training/modules/test/1-introduction/"


class FakeClient:
    authenticated = True

    async def __aenter__(self) -> "FakeClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        pass

    async def get_auth_status(self) -> SimpleNamespace:
        return SimpleNamespace(isAuthenticated=self.authenticated, statusMessage="Not logged in")


class FakeAI:
    calls = 0
    instructions: ClassVar[list[str]] = []

    def __init__(self, client: object, *, model: str = "auto") -> None:
        pass

    async def generate(
        self, unit: UnitSource, language: str, skills: str, prefix: str, instructions: str = ""
    ) -> ChapterDraft:
        type(self).calls += 1
        type(self).instructions.append(instructions)
        return ChapterDraft.model_validate(
            {
                "title": unit.title,
                "segments": [{"segmentId": prefix + "-s1", "text": "Eine verständliche Einführung."}],
                "keyTakeaways": ["Verstehen.", "Prüfen.", "Anwenden."],
                "visuals": [
                    {
                        "id": prefix + "-v1",
                        "kind": "takeaway",
                        "title": "Verstehen",
                        "caption": "Erst verstehen.",
                        "drivingText": "Erst verstehen",
                        "segmentIds": [prefix + "-s1"],
                    }
                ],
            }
        )


class FakeVoice:
    def generate(self, text: str) -> VoiceAudio:
        return VoiceAudio(np.full(24000, 0.1, dtype=np.float32), 24000)


def fake_media(
    source_url: str,
    title: str,
    drafts: list[tuple[str, ChapterDraft | Future[ChapterDraft]]],
    output: Path,
    key: Ed25519PrivateKey,
    *,
    language: str,
    model_cache: Path,
    progress: Callable[[int, int], None] | None,
    cancel: threading.Event | None,
    audio_cache: Path | None = None,
    exam_code: str | None = None,
    official_title: str | None = None,
    original_url: str | None = None,
    authoring_notes: str = "",
    chapter_parallelism: int = 2,
    speech_processes: bool = False,
    timing: Callable[[int, str, str, int, int, int], None] | None = None,
    voice_gender: str | None = None,
) -> Path:
    return package_media(
        source_url,
        title,
        drafts,
        output,
        key,
        model_cache=model_cache,
        language=language,
        progress=progress,
        cancel=cancel,
        audio_cache=audio_cache,
        exam_code=exam_code,
        official_title=official_title,
        original_url=original_url,
        authoring_notes=authoring_notes,
        chapter_parallelism=chapter_parallelism,
        timing=timing,
        voice_gender=voice_gender,
    )


def install_fakes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, source: CourseSource | None = None) -> None:
    monkeypatch.setenv("CARLEARN_STUDIO_HOME", str(tmp_path / "state"))
    monkeypatch.setattr("learnontheroad_studio.builder.CopilotClient", FakeClient)
    monkeypatch.setattr("learnontheroad_studio.builder.StudioCopilot", FakeAI)
    if source is None:
        source = CourseSource(URL, "Einführung", "", [UnitSource(URL, "Grundlagen", "Original Learn data")])
    monkeypatch.setattr("learnontheroad_studio.builder.LearnCrawler.crawl", lambda self, url: source)
    monkeypatch.setattr("learnontheroad_studio.builder.package_media", fake_media)
    monkeypatch.setattr("learnontheroad_studio.packaging.load_voice", lambda *_args, **_kwargs: FakeVoice())


def read_manifest(path: Path) -> dict[str, object]:
    with zipfile.ZipFile(path) as archive:
        manifest: dict[str, object] = json.loads(archive.read("manifest.json"))
    return manifest


CERT_SOURCE = CourseSource(
    URL,
    "Learn page heading",
    "",
    [UnitSource(URL, "Grundlagen", "Original Learn data")],
    exam_code="GH-200",
    official_title="GitHub Actions",
)


def test_official_identity_is_written_and_can_be_overridden(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path, CERT_SOURCE)
    events: list[ProgressEvent] = []
    result = build_package(URL, "de", tmp_path / "a", progress=events.append)
    manifest = read_manifest(result.package_path)
    assert (result.title, result.exam_code) == ("GitHub Actions", "GH-200")
    assert manifest["title"] == "GitHub Actions"
    assert manifest["examCode"] == "GH-200"
    assert manifest["officialTitle"] == "GitHub Actions"
    assert events[-1].params["examCode"] == "GH-200"
    assert display_title(result.title, result.exam_code) == "GH-200 · GitHub Actions"

    edited = build_package(URL, "de", tmp_path / "b", title="Actions kompakt", exam_code="")
    manifest = read_manifest(edited.package_path)
    assert manifest["title"] == "Actions kompakt"
    assert "examCode" not in manifest
    assert manifest["officialTitle"] == "GitHub Actions"


def test_invalid_overrides_fail_before_crawling(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path, CERT_SOURCE)
    with pytest.raises(ValueError, match="Exam code"):
        build_package(URL, "de", tmp_path / "out", exam_code="not a code")
    with pytest.raises(ValueError, match="markup"):
        build_package(URL, "de", tmp_path / "out", title="<b>x</b>")


def test_unit_provenance_survives_public_build_cache_and_retitle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    second_url = "https://learn.microsoft.com/de-de/training/modules/test/2-next/"
    source = CourseSource(
        URL,
        "Kurs",
        "",
        [UnitSource(URL, "Erstes Kapitel", "First"), UnitSource(second_url, "Zweites Kapitel", "Second")],
    )
    install_fakes(monkeypatch, tmp_path, source)
    for _ in range(2):
        result = build_package(URL, "de", tmp_path / "out")
        with zipfile.ZipFile(result.package_path) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        assert [chapter["sourceUrl"] for chapter in manifest["chapters"]] == [URL, second_url]
        for chapter, url in zip(manifest["chapters"], [URL, second_url], strict=True):
            assert chapter["segments"]
            assert all(segment["sourceUrl"] == url for segment in chapter["segments"])
    retitle_package(result.package_path, title="Umbenannt")
    with zipfile.ZipFile(result.package_path) as archive:
        renamed = json.loads(archive.read("manifest.json"))
    assert renamed["chapters"] == manifest["chapters"]


def test_retitle_rewrites_and_resigns_without_rebuilding(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path, CERT_SOURCE)
    original = build_package(URL, "de", tmp_path / "out")
    before = read_manifest(original.package_path)
    renamed = retitle_package(original.package_path, title="Meine Actions", exam_code="gh-200")
    after = read_manifest(renamed.package_path)
    assert (renamed.title, renamed.exam_code) == ("Meine Actions", "GH-200")
    assert after["id"] == before["id"]
    assert after["chapters"] == before["chapters"]
    assert renamed.sha256 != original.sha256
    # retitling again verifies the new signature against the Studio key
    cleared = retitle_package(renamed.package_path, exam_code="")
    assert (cleared.title, cleared.exam_code) == ("Meine Actions", None)
    assert "examCode" not in read_manifest(cleared.package_path)


def test_retitle_sets_validates_and_removes_original_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path, CERT_SOURCE)
    package = build_package(URL, "de", tmp_path / "out").package_path
    link = "https://example.org/kurs?x=1"
    retitle_package(package, source_url=f"  {link} ")
    assert read_manifest(package)["originalUrl"] == link
    for bad in ("http://example.org/", "javascript:alert(1)", "https://example.org/a b", "https://x.org/" + "a" * 2048):
        with pytest.raises(ValueError, match="Original URL"):
            retitle_package(package, source_url=bad)
    assert read_manifest(package)["originalUrl"] == link
    retitle_package(package, source_url="")
    assert "originalUrl" not in read_manifest(package)


def test_retitle_rejects_foreign_packages(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path, CERT_SOURCE)
    package = build_package(URL, "de", tmp_path / "out").package_path
    foreign = Ed25519PrivateKey.generate()
    with pytest.raises(ValueError, match="not signed by this Studio"):
        retitle_core(package, foreign, title="Fremd")


def test_public_api_produces_signed_package_and_reuses_validated_drafts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    install_fakes(monkeypatch, tmp_path)
    monkeypatch.setattr(FakeAI, "calls", 0)
    events: list[ProgressEvent] = []
    result = build_package(URL, "de", tmp_path / "output", progress=events.append)
    assert result.package_path.exists()
    assert len(result.sha256) == 64
    assert result.language == "de-DE"
    assert result.chapter_count == 1
    assert result.duration_ms > 1000
    assert events[-1].progress == 100
    assert events[-1].stage == "completed"
    cached = build_package(URL, "de", tmp_path / "output")
    assert cached.chapter_count == result.chapter_count
    assert FakeAI.calls == 1


def test_original_url_and_authoring_notes_are_kept_and_key_the_draft_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_fakes(monkeypatch, tmp_path)
    monkeypatch.setattr(FakeAI, "calls", 0)
    monkeypatch.setattr(FakeAI, "instructions", [])
    entered = URL + "?practice-assessment-type=certification#certification-prepare-for-the-exam"
    plain = build_package(entered, "de", tmp_path / "plain")
    manifest = read_manifest(plain.package_path)
    assert manifest["originalUrl"] == entered
    assert plain.original_url == entered
    assert "authoringNotes" not in manifest
    noted = build_package(entered, "de", tmp_path / "noted", instructions="  Fokus auf Prüfungsfragen  ")
    assert read_manifest(noted.package_path)["authoringNotes"] == "Fokus auf Prüfungsfragen"
    assert noted.authoring_notes == "Fokus auf Prüfungsfragen"
    build_package(entered, "de", tmp_path / "again", instructions="Fokus auf Prüfungsfragen")
    build_package(entered, "de", tmp_path / "changed", instructions="Kurze Kapitel")
    build_package(entered, "de", tmp_path / "none", instructions="   ")
    assert FakeAI.instructions == ["", "Fokus auf Prüfungsfragen", "Kurze Kapitel"]


def test_voice_choice_is_written_to_manifest_and_default_stays(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path)
    loaded: list[object] = []

    def load(*_args: object, **kwargs: object) -> FakeVoice:
        loaded.append(kwargs.get("gender"))
        return FakeVoice()

    monkeypatch.setattr("learnontheroad_studio.packaging.load_voice", load)
    default = build_package(URL, "de", tmp_path / "default")
    assert default.voice == "male"
    assert read_manifest(default.package_path)["voice"] == {
        "gender": "male",
        "id": "de_DE-thorsten-high",
        "license": "CC0-1.0",
        "attribution": "Piper voice Thorsten (Thorsten-Voice dataset, Thorsten Müller)",
    }
    female = build_package(URL, "de", tmp_path / "female", voice="Female")
    assert female.voice == "female"
    manifest = read_manifest(female.package_path)
    assert cast(dict[str, str], manifest["voice"])["id"] == "de_DE-kerstin-low"
    assert loaded == ["male", "female"]
    with pytest.raises(ValueError, match="Unsupported voice"):
        build_package(URL, "de", tmp_path / "bad", voice="robot")


@pytest.mark.parametrize(
    ("notes", "message"),
    [("x" * 2001, "2000"), ("<<<SOURCE_UNIT", "delimiters"), ("<script>alert(1)</script>", "markup")],
)
def test_unsafe_authoring_notes_fail_before_crawling(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, notes: str, message: str
) -> None:
    install_fakes(monkeypatch, tmp_path)
    monkeypatch.setattr(FakeAI, "calls", 0)
    with pytest.raises(ValueError, match=message):
        build_package(URL, "de", tmp_path / "out", instructions=notes)
    assert FakeAI.calls == 0


def test_cancelled_build_never_generates_package(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path)
    stop = threading.Event()
    stop.set()
    with pytest.raises(RuntimeError, match="cancelled"):
        build_package(URL, "de", tmp_path / "output", cancel=stop)
    assert not (tmp_path / "output" / "course.clpkg").exists()


def test_missing_authentication_is_reported_exactly(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path)
    monkeypatch.setattr(FakeClient, "authenticated", False)
    with pytest.raises(RuntimeError, match="Copilot authentication failed: Not logged in"):
        build_package(URL, "de", tmp_path / "output")


@pytest.mark.parametrize("parallelism", [2, 3, 4, 5])
def test_parallel_drafts_are_bounded_isolated_and_ordered(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, parallelism: int
) -> None:
    source = CourseSource(URL, "Kurs", "", [UnitSource(URL + str(i), f"Kapitel {i}", f"Inhalt {i}") for i in range(7)])
    install_fakes(monkeypatch, tmp_path, source)
    media = Mock(wraps=fake_media)
    monkeypatch.setattr("learnontheroad_studio.builder.package_media", media)
    active = peak = 0
    finished: list[str] = []
    instances: list[FakeAI] = []

    class ConcurrentAI(FakeAI):
        async def generate(
            self, unit: UnitSource, language: str, skills: str, prefix: str, instructions: str = ""
        ) -> ChapterDraft:
            nonlocal active, peak
            instances.append(self)
            active += 1
            peak = max(peak, active)
            try:
                # First wave must overlap, then deliberately complete chapter 2 before chapter 1.
                async with asyncio.timeout(3):
                    while len(instances) < parallelism or (prefix == "c1" and "c2" not in finished):
                        await asyncio.sleep(0)
                draft = await super().generate(unit, language, skills, prefix, instructions)
                finished.append(prefix)
                return draft
            finally:
                active -= 1

    monkeypatch.setattr("learnontheroad_studio.builder.StudioCopilot", ConcurrentAI)
    events: list[ProgressEvent] = []
    result = build_package(URL, "de", tmp_path / "out", chapter_parallelism=parallelism, progress=events.append)
    assert media.call_args.kwargs["chapter_parallelism"] == parallelism
    assert peak == parallelism
    assert active == 0
    assert len({id(instance) for instance in instances}) == 7
    assert finished.index("c2") < finished.index("c1")
    manifest = read_manifest(result.package_path)
    chapters = manifest["chapters"]
    assert isinstance(chapters, list)
    assert [item["title"] for item in chapters] == [unit.title for unit in source.units]
    for field in ("draftsCompleted", "mediaCompleted"):
        counts = [int(event.params[field]) for event in events if field in event.params]
        assert counts == sorted(counts)
        assert counts[-1] == 7
    assert [event.progress for event in events] == sorted(event.progress for event in events)
    for event in events:
        index = event.params.get("chapter", 0)
        if isinstance(index, int) and index > 0:
            assert event.params["title"] == source.units[index - 1].title
    # The concurrency limit is execution policy, not content: neither draft nor audio cache is invalidated.
    build_package(URL, "de", tmp_path / "again", chapter_parallelism=5 if parallelism == 2 else 2)
    assert len(instances) == 7


@pytest.mark.parametrize("failure", [False, True])
def test_active_ai_requests_are_drained_on_cancel_or_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: bool
) -> None:
    source = CourseSource(URL, "Kurs", "", [UnitSource(URL + str(i), f"Kapitel {i}", str(i)) for i in range(2)])
    install_fakes(monkeypatch, tmp_path, source)
    stop = threading.Event()
    active: set[str] = set()
    drained: set[str] = set()

    class WaitingAI(FakeAI):
        async def generate(
            self, unit: UnitSource, language: str, skills: str, prefix: str, instructions: str = ""
        ) -> ChapterDraft:
            active.add(prefix)
            try:
                if prefix == "c2":
                    if failure:
                        raise ValueError("Chapter generation failed")
                    stop.set()
                await asyncio.Event().wait()
                raise AssertionError("Unreachable")
            finally:
                drained.add(prefix)

    monkeypatch.setattr("learnontheroad_studio.builder.StudioCopilot", WaitingAI)
    with pytest.raises(ValueError if failure else RuntimeError, match="failed" if failure else "cancelled"):
        build_package(URL, "de", tmp_path / "out", cancel=stop)
    assert active == drained == {"c1", "c2"}
    assert not (tmp_path / "out" / "course.clpkg").exists()
    assert not list((tmp_path / "state" / "drafts").glob("*.tmp"))


def test_media_starts_before_all_drafts_and_cached_resume_does_not_load_voice(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source = CourseSource(URL, "Kurs", "", [UnitSource(URL + str(i), f"Kapitel {i}", str(i)) for i in range(2)])
    install_fakes(monkeypatch, tmp_path, source)
    synthesized = threading.Event()
    waiting_for_media = False

    class ObservedVoice(FakeVoice):
        def generate(self, text: str) -> VoiceAudio:
            assert waiting_for_media
            synthesized.set()
            return super().generate(text)

    class PipelinedAI(FakeAI):
        async def generate(
            self,
            unit: UnitSource,
            language: str,
            skills: str,
            prefix: str,
            instructions: str = "",
        ) -> ChapterDraft:
            nonlocal waiting_for_media
            if prefix == "c2":
                waiting_for_media = True
                async with asyncio.timeout(3):
                    while not synthesized.is_set():
                        await asyncio.sleep(0.01)
            return await super().generate(unit, language, skills, prefix, instructions)

    monkeypatch.setattr("learnontheroad_studio.packaging.load_voice", lambda *_args, **_kwargs: ObservedVoice())
    monkeypatch.setattr("learnontheroad_studio.builder.StudioCopilot", PipelinedAI)
    events: list[ProgressEvent] = []
    result = build_package(URL, "de", tmp_path / "first", progress=events.append)
    assert synthesized.is_set()
    assert result.chapter_count == 2
    assert [event.progress for event in events] == sorted(event.progress for event in events)

    # Production's lazy speech pool must remain unopened when all audio is cached.
    monkeypatch.setattr("learnontheroad_studio.builder.package_media", package_media)
    prepare = Mock(side_effect=AssertionError("Cached audio must not load a model"))
    monkeypatch.setattr("learnontheroad_studio.speech_pool.prepare_voice", prepare)
    resumed = build_package(URL, "de", tmp_path / "second")
    assert resumed.chapter_count == 2
    prepare.assert_not_called()


def test_media_failure_cancels_pending_drafts_and_preserves_previous_package(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source = CourseSource(URL, "Kurs", "", [UnitSource(URL + str(i), f"Kapitel {i}", str(i)) for i in range(2)])
    install_fakes(monkeypatch, tmp_path, source)
    drained = threading.Event()

    class WaitingAI(FakeAI):
        async def generate(
            self,
            unit: UnitSource,
            language: str,
            skills: str,
            prefix: str,
            instructions: str = "",
        ) -> ChapterDraft:
            if prefix == "c2":
                try:
                    await asyncio.Event().wait()
                finally:
                    drained.set()
            return await super().generate(unit, language, skills, prefix, instructions)

    class FailedVoice:
        def generate(self, _text: str) -> VoiceAudio:
            raise RuntimeError("Measured voice failure")

    monkeypatch.setattr("learnontheroad_studio.builder.StudioCopilot", WaitingAI)
    monkeypatch.setattr("learnontheroad_studio.packaging.load_voice", lambda *_args, **_kwargs: FailedVoice())
    output = tmp_path / "out"
    output.mkdir()
    (output / "course.clpkg").write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="Measured voice failure"):
        build_package(URL, "de", output)
    assert drained.is_set()
    assert (output / "course.clpkg").read_bytes() == b"previous"
    assert len(list((tmp_path / "state" / "drafts").glob("*.json"))) == 1


def test_cancel_during_overlapping_media_drains_work_without_publishing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    install_fakes(monkeypatch, tmp_path)
    external_cancel = threading.Event()
    drained = threading.Event()

    def synthesis(
        _voice: object,
        _draft: ChapterDraft,
        _cache: Path,
        *,
        cancel: threading.Event,
        **_kwargs: object,
    ) -> object:
        external_cancel.set()
        try:
            assert cancel.wait(timeout=3)
            raise InterruptedError("Package generation cancelled")
        finally:
            drained.set()

    monkeypatch.setattr("learnontheroad_studio.packaging.cached_synthesize_chapter", synthesis)
    with pytest.raises(RuntimeError, match="cancelled"):
        build_package(URL, "de", tmp_path / "out", cancel=external_cancel)
    assert drained.is_set()
    assert not (tmp_path / "out" / "course.clpkg").exists()
    assert len(list((tmp_path / "state" / "drafts").glob("*.json"))) == 1


@pytest.mark.parametrize("value", [1, 6, 0, True, 2.5, "3"])
def test_parallelism_rejected_before_io(tmp_path: Path, value: int) -> None:
    with pytest.raises(ValueError, match="between 2 and 5"):
        build_package(URL, "de", tmp_path / "out", chapter_parallelism=value)
    assert not (tmp_path / "out").exists()


def test_progress_texts_default_to_german_with_stable_keys(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path)
    monkeypatch.delenv("CARLEARN_STUDIO_UI_LANGUAGE", raising=False)
    events: list[ProgressEvent] = []
    build_package(URL, "de", tmp_path / "output", progress=events.append)
    assert [*dict.fromkeys(event.stage for event in events)] == ["crawl", "structure", "media", "completed"]
    assert events[0].message == "Lerneinheiten auf Microsoft Learn werden ermittelt"
    assert events[1].message == "1 Lerneinheiten gefunden"
    draft = next(
        event for event in events if event.message_key == "phase.draft" and event.params["phaseCompleted"] == 1
    )
    assert draft.message.startswith("Kapitel 1: Text 1/1")
    assert draft.params["title"] == "Grundlagen"
    assert draft.params["course"] == "Einführung"
    assert draft.params["examCode"] == ""
    assert draft.params["draftsCompleted"] == 1
    assert "course" not in events[0].params
    phases = {event.params.get("phase") for event in events}
    assert {"crawl", "draft", "synthesis", "encode", "visuals", "packaging"} <= phases
    for event in events:
        assert event.message == MESSAGES["de"][event.message_key].format_map(event.params)
    assert events[-1].message == "Fertig: Einführung"


@pytest.mark.parametrize("explicit", [True, False])
def test_progress_texts_switch_to_english(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, explicit: bool) -> None:
    install_fakes(monkeypatch, tmp_path)
    monkeypatch.setenv("CARLEARN_STUDIO_UI_LANGUAGE", "de" if explicit else "en-US")
    events: list[ProgressEvent] = []
    build_package(URL, "de", tmp_path / "output", progress=events.append, ui_language="en" if explicit else None)
    for event in events:
        assert event.message == MESSAGES["en"][event.message_key].format_map(event.params)
    assert events[0].message == "Discovering Microsoft Learn units"
    assert any(event.message == "Audio and visuals: chapter 1/1" for event in events)


def test_ui_language_catalogs_are_complete_and_fall_back_to_german() -> None:
    assert MESSAGES["de"].keys() == MESSAGES["en"].keys()
    assert resolve_ui_language("fr") == "de"
    assert resolve_ui_language("EN_gb") == "en"
