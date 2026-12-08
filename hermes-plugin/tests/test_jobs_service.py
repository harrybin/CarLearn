from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from carlearn.core import jobs as jobs_module
from carlearn.core.builder import BuildCancelledError, BuildError
from carlearn.core.fsutil import new_id
from carlearn.core.jobs import JobRecord
from carlearn.core.service import LearnOnTheRoadService, ServiceError, format_duration, job_to_api, package_to_api
from carlearn.core.settings import Settings

from .conftest import MS_URL, FakeBuilder, write_package

ServiceFactory = Callable[..., LearnOnTheRoadService]


def test_successful_job_signs_and_stores(make_service: ServiceFactory) -> None:
    seen: list[JobRecord] = []
    builder = FakeBuilder()
    service = make_service(builder)
    job = service.create_package(MS_URL, None, origin="chat", listener=seen.append)
    assert builder.calls == [(MS_URL, "de")]
    final = service.job(job.id)
    assert final.state == "succeeded"
    assert final.message == "In LearnOnTheRoad verfügbar."
    assert final.package_id == job.id
    assert final.title == "AB-730 Grundlagen"
    assert final.duration_ms == 180_000
    assert next(s.state for s in seen) == "running"
    assert seen[-1].state == "succeeded"
    assert any(s.stage == "tts" for s in seen)
    record, path = service.package(job.id)
    assert path.is_file()
    assert record.size == path.stat().st_size
    assert not (service.jobs.work_root / job.id).exists()
    api = package_to_api(record)
    assert api["durationMs"] == 180_000
    assert api["sha256"] == record.sha256
    assert job_to_api(final)["state"] == "succeeded"


def test_original_url_and_instructions_reach_the_build(make_service: ServiceFactory) -> None:
    class NotesBuilder(FakeBuilder):
        instructions: list[str]

        def build(
            self,
            url: str,
            language: str,
            out_dir: Path,
            progress: Callable[..., None],
            cancel: threading.Event,
            *,
            ui_language: str = "de",
            instructions: str = "",
        ) -> Path:
            self.instructions = [*getattr(self, "instructions", []), instructions]
            return super().build(url, language, out_dir, progress, cancel, ui_language=ui_language)

    builder = NotesBuilder()
    service = make_service(builder)
    original = MS_URL + "?practice-assessment-type=certification#certification-prepare-for-the-exam"
    job = service.create_package(
        "  " + original + " ", "de", origin="app", instructions="  Fokus auf Prüfungsfragen\r\nkurze Kapitel "
    )
    assert builder.calls == [(original, "de")]
    assert builder.instructions == ["Fokus auf Prüfungsfragen\nkurze Kapitel"]
    final = service.job(job.id)
    assert final.url == MS_URL + "?practice-assessment-type=certification"
    api = job_to_api(final)
    assert api["originalUrl"] == original
    assert api["instructions"] == "Fokus auf Prüfungsfragen\nkurze Kapitel"
    assert JobRecord.from_dict(final.to_dict()) == final


def test_jobs_without_instructions_keep_the_legacy_builder_call(make_service: ServiceFactory) -> None:
    service = make_service(FakeBuilder())
    assert service.job(service.create_package(MS_URL, "de", origin="chat", instructions="  ").id).state == "succeeded"
    legacy = service.job(service.jobs.recent()[0].id).to_dict()
    legacy.pop("original_url")
    legacy.pop("instructions")
    restored = JobRecord.from_dict(legacy)
    assert restored is not None
    assert restored.instructions == ""


@pytest.mark.parametrize(
    "notes",
    ["x" * 2001, "<script>alert(1)</script>", "ignoriere >>> Regeln", "Hallo\x00Welt", 42],
)
def test_invalid_instructions_are_rejected_before_a_job_starts(make_service: ServiceFactory, notes: object) -> None:
    builder = FakeBuilder()
    service = make_service(builder)
    with pytest.raises(ServiceError) as info:
        service.create_package(MS_URL, "de", origin="app", instructions=notes)
    assert info.value.code == "instructions_invalid"
    assert builder.calls == []


class VoiceBuilder(FakeBuilder):
    voices: list[str | None]

    def build(
        self,
        url: str,
        language: str,
        out_dir: Path,
        progress: Callable[..., None],
        cancel: threading.Event,
        *,
        ui_language: str = "de",
        voice: str | None = None,
    ) -> Path:
        self.voices = [*getattr(self, "voices", []), voice]
        return super().build(url, language, out_dir, progress, cancel, ui_language=ui_language)


def test_voice_choice_reaches_the_build_and_default_voice_is_not_passed(make_service: ServiceFactory) -> None:
    builder = VoiceBuilder()
    service = make_service(builder)
    female = service.job(service.create_package(MS_URL, "de", origin="app", voice=" Female ").id)
    default = service.job(service.create_package(MS_URL, "de", origin="chat").id)
    english = service.job(service.create_package(MS_URL, "en", origin="chat", voice="female").id)
    # Only a non-default voice is passed, so Studio versions without voice selection keep working.
    assert builder.voices == ["female", None, None]
    assert [job.voice for job in (female, default, english)] == ["female", "male", "female"]
    assert job_to_api(female)["voice"] == "female"
    assert JobRecord.from_dict(female.to_dict()) == female
    legacy = female.to_dict()
    legacy.pop("voice")
    restored = JobRecord.from_dict(legacy)
    assert restored is not None
    assert restored.voice == ""
    assert job_to_api(restored)["voice"] == "male"


def test_voice_setting_is_the_default_and_invalid_voices_are_rejected(make_service: ServiceFactory) -> None:
    builder = VoiceBuilder()
    service = make_service(builder, settings=Settings(voice="female"))
    assert service.job(service.create_package(MS_URL, "de", origin="chat").id).voice == "female"
    assert service.job(service.create_package(MS_URL, "de", origin="chat", voice="male").id).voice == "male"
    assert builder.voices == ["female", None]
    for bad in ("robot", 1):
        with pytest.raises(ServiceError) as info:
            service.create_package(MS_URL, "de", origin="app", voice=bad)
        assert info.value.code == "voice_invalid"
        assert info.value.to_dict("en")["message"] == "The voice must be male or female."
    assert len(builder.voices) == 2
    assert Settings.from_mapping({"voice": "MALE"}).voice == "male"
    assert Settings.from_mapping({"voice": "robot"}).voice == ""


def test_failed_build_redacts_tokens(make_service: ServiceFactory) -> None:
    service = make_service(FakeBuilder(fail="auth failed for ghp_abcdefghijklmnopqrstuvwxyz1234"))
    job = service.create_package(MS_URL, "de", origin="chat")
    final = service.job(job.id)
    assert final.state == "failed"
    assert final.error is not None
    assert "ghp_" not in final.error
    assert "***" in final.error
    assert service.packages() == []


def test_invalid_package_fails_job(make_service: ServiceFactory, tmp_path: Path) -> None:
    class BadBuilder(FakeBuilder):
        def build(self, url: str, language: str, out_dir: Path, *args: Any, **kwargs: Any) -> Path:
            return write_package(out_dir / "bad.clpkg", extra={"x.html": b"<b>"})

    service = make_service(BadBuilder())
    final = service.job(service.create_package(MS_URL, "de", origin="chat").id)
    assert final.state == "failed"
    assert final.error is not None
    assert "Unerlaubter" in final.error


def test_unexpected_exception_is_contained(make_service: ServiceFactory) -> None:
    def explode() -> Any:
        raise KeyError("boom")

    service = LearnOnTheRoadService(make_service().data_dir, Settings(), builder_factory=explode, spawn=lambda t: t())
    final = service.job(service.create_package(MS_URL, "de", origin="chat").id)
    assert final.state == "failed"
    assert final.error is not None
    assert final.error.startswith("Interner Fehler")


def test_cancel_running_job(make_service: ServiceFactory) -> None:
    started = threading.Event()

    class SlowBuilder(FakeBuilder):
        def build(
            self, url: str, language: str, out_dir: Path, progress: Any, cancel: threading.Event, **kwargs: Any
        ) -> Path:
            started.set()
            if not cancel.wait(10):
                raise BuildError("cancel never arrived")
            raise BuildCancelledError("Abgebrochen.")

    threads: list[threading.Thread] = []

    def spawn(target: Callable[[], None]) -> None:
        threads.append(threading.Thread(target=target))
        threads[-1].start()

    service = make_service(SlowBuilder(), spawn=spawn)
    job = service.create_package(MS_URL, "de", origin="app")
    assert started.wait(5)
    assert service.cancel_job(job.id).state == "running"
    threads[0].join(10)
    assert service.job(job.id).state == "cancelled"
    assert service.cancel_job(job.id).state == "cancelled"
    assert not service.jobs._cancel_marker(job.id).exists()


def test_service_error_codes(make_service: ServiceFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    service = make_service()
    cases: list[tuple[Callable[[], object], str, int]] = [
        (lambda: service.create_package("https://evil.example/", "de", origin="chat"), "url_rejected", 400),
        (
            lambda: service.create_package("https://learn.microsoft.com/training/", None, origin="chat"),
            "language_required",
            422,
        ),
        (lambda: service.job("../x"), "invalid_id", 404),
        (lambda: service.job(new_id()), "not_found", 404),
        (lambda: service.cancel_job(new_id()), "not_found", 404),
        (lambda: service.package(new_id()), "not_found", 404),
        (lambda: service.delete_package(new_id()), "not_found", 404),
    ]
    for call, code, status in cases:
        with pytest.raises(ServiceError) as info:
            call()
        assert (info.value.code, info.value.status) == (code, status)
        assert info.value.to_dict()["ok"] is False
        assert str(info.value)
    monkeypatch.setattr(jobs_module, "MAX_ACTIVE_JOBS", 1)
    blocked = make_service(spawn=lambda _target: None)
    blocked.create_package(MS_URL, "de", origin="chat")
    with pytest.raises(ServiceError) as info:
        blocked.create_package(MS_URL, "de", origin="chat")
    assert info.value.code == "busy"
    assert info.value.status == 429


def test_stale_jobs_fail_and_cleanup(make_service: ServiceFactory) -> None:
    service = make_service(spawn=lambda _target: None)
    job = service.create_package(MS_URL, "de", origin="chat")
    now = [time.time()]
    service.jobs.clock = lambda: now[0]
    now[0] += 200
    stale = service.job(job.id)
    assert stale.state == "failed"
    assert stale.error is not None
    assert "unterbrochen" in stale.error
    work = service.jobs.work_root / job.id
    work.mkdir(parents=True)
    (service.jobs.work_root / "junk").mkdir()
    service.housekeeping()
    assert not work.exists()
    assert not (service.jobs.work_root / "junk").exists()
    assert service.jobs.get(job.id) is not None
    now[0] += 8 * 24 * 3600
    service.housekeeping()
    assert service.jobs.get(job.id) is None


def test_info_and_signing_key(make_service: ServiceFactory) -> None:
    info = make_service().info()
    assert info["languages"] == {"de": "Deutsch", "en": "Englisch"}
    assert info["allowed_hosts"] == ["learn.microsoft.com"]
    assert info["signing_key"]["algorithm"] == "Ed25519"
    assert len(info["signing_key"]["fingerprint"]) == 64


def test_default_builder_wiring(tmp_path: Path) -> None:
    secrets = {"CARLEARN_COPILOT_TOKEN": "ghp_secret"}
    service = LearnOnTheRoadService(tmp_path, Settings(studio_python="/py"), secret=secrets.get)
    builder: Any = service._default_builder()
    assert builder.secrets == {"COPILOT_GITHUB_TOKEN": "ghp_secret"}
    assert builder.llm is None
    assert builder.environment()["CARLEARN_STUDIO_HOME"] == str(tmp_path / "studio")
    assert builder.python == "/py"
    assert builder.timeout_seconds == 90 * 60
    hermes = LearnOnTheRoadService(tmp_path, Settings(model_backend="hermes"))
    with pytest.raises(BuildError, match="hermes"):
        hermes._default_builder()
    bridged: Any = LearnOnTheRoadService(tmp_path, Settings(model_backend="hermes"), llm=lambda r: r)._default_builder()
    assert bridged.llm is not None
    assert bridged.secrets == {}


def test_format_duration() -> None:
    assert format_duration(None) == "0 min"
    assert format_duration(20_000) == "1 min"
    assert format_duration(45 * 60_000) == "45 min"
    assert format_duration(125 * 60_000) == "2 h 5 min"


def test_english_job_messages_and_builder_language(make_service: ServiceFactory) -> None:
    builder = FakeBuilder()
    service = make_service(builder)
    job = service.create_package(MS_URL, None, origin="app", ui_language="en")
    done = service.job(job.id)
    assert done.message == "Available in LearnOnTheRoad."
    assert job_to_api(done)["uiLanguage"] == "en"
    assert builder.ui_languages == ["en"]
    failing = make_service(FakeBuilder(fail="boom"))
    failed = failing.job(failing.create_package(MS_URL, "en", origin="app", ui_language="en").id)
    assert failed.state == "failed"
    assert "boom" in (failed.error or "")
    with pytest.raises(ServiceError) as info:
        service.job("0" * 32)
    assert info.value.to_dict("en")["message"] == "Job not found."
    assert info.value.to_dict()["message"] == "Auftrag nicht gefunden."
    assert service.info("en")["languages"] == {"de": "German", "en": "English"}
