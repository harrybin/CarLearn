import threading
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from carlearn_studio.crawler import CourseSource, UnitSource
from carlearn_studio.media import VoiceAudio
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
