import threading
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from carlearn_studio.crawler import CourseSource, UnitSource
from carlearn_studio.media import VoiceAudio
from carlearn_studio.messages import MESSAGES, resolve_ui_language
from carlearn_studio.models import ChapterDraft
from carlearn_studio.packaging import build_package as package_media
from carlearn_studio.pipeline import ProgressEvent, build_package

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

    def __init__(self, client: object, *, model: str = "auto") -> None:
        pass

    async def generate(self, unit: UnitSource, language: str, skills: str, prefix: str) -> ChapterDraft:
        type(self).calls += 1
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
    drafts: list[tuple[str, ChapterDraft]],
    output: Path,
    key: Ed25519PrivateKey,
    *,
    language: str,
    model_cache: Path,
    progress: Callable[[int, int], None] | None,
    cancel: threading.Event | None,
    audio_cache: Path | None = None,
) -> Path:
    return package_media(
        source_url,
        title,
        drafts,
        output,
        key,
        voice=FakeVoice(),
        language=language,
        progress=progress,
        cancel=cancel,
        audio_cache=audio_cache,
    )


def install_fakes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CARLEARN_STUDIO_HOME", str(tmp_path / "state"))
    monkeypatch.setattr("carlearn_studio.builder.CopilotClient", FakeClient)
    monkeypatch.setattr("carlearn_studio.builder.StudioCopilot", FakeAI)
    source = CourseSource(URL, "Einführung", "", [UnitSource(URL, "Grundlagen", "Original Learn data")])
    monkeypatch.setattr("carlearn_studio.builder.LearnCrawler.crawl", lambda self, url: source)
    monkeypatch.setattr("carlearn_studio.builder.package_media", fake_media)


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


STAGES = ["crawl", "structure", "structure", "structure", "media", "media", "completed"]
KEYS = [
    "crawl.discovering",
    "structure.discovered",
    "structure.chapter",
    "structure.chapter",
    "media.start",
    "media.chapter",
    "completed",
]


def test_progress_texts_default_to_german_with_stable_keys(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_fakes(monkeypatch, tmp_path)
    monkeypatch.delenv("CARLEARN_STUDIO_UI_LANGUAGE", raising=False)
    events: list[ProgressEvent] = []
    build_package(URL, "de", tmp_path / "output", progress=events.append)
    assert [event.stage for event in events] == STAGES
    assert [event.message_key for event in events] == KEYS
    assert events[0].message == "Lerneinheiten auf Microsoft Learn werden ermittelt"
    assert events[1].message == "1 Lerneinheiten gefunden"
    assert events[3].message == "Kapitel 1/1: Grundlagen"
    assert events[3].params == {"completed": 1, "total": 1, "course": "Einführung", "title": "Grundlagen"}
    assert "course" not in events[0].params
    assert events[4].params["title"] == events[5].params["title"] == "Grundlagen"
    assert events[-1].message == "Fertig: Einführung"


@pytest.mark.parametrize("explicit", [True, False])
def test_progress_texts_switch_to_english(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, explicit: bool) -> None:
    install_fakes(monkeypatch, tmp_path)
    monkeypatch.setenv("CARLEARN_STUDIO_UI_LANGUAGE", "de" if explicit else "en-US")
    events: list[ProgressEvent] = []
    build_package(URL, "de", tmp_path / "output", progress=events.append, ui_language="en" if explicit else None)
    assert [event.message_key for event in events] == KEYS
    assert events[0].message == "Discovering Microsoft Learn units"
    assert events[-2].message == "Audio and visuals: chapter 1/1"


def test_ui_language_catalogs_are_complete_and_fall_back_to_german() -> None:
    assert MESSAGES["de"].keys() == MESSAGES["en"].keys()
    assert resolve_ui_language("fr") == "de"
    assert resolve_ui_language("EN_gb") == "en"
