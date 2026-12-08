from __future__ import annotations

import json
import threading
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from carlearn.core.builder import BuildError, ProgressUpdate
from carlearn.core.service import LearnOnTheRoadService
from carlearn.core.settings import Settings

MS_URL = "https://learn.microsoft.com/de-de/training/modules/intro-to-azure/"


def write_package(
    path: Path,
    *,
    course_id: str = "ab-730",
    title: str = "AB-730 Grundlagen",
    language: str = "de",
    durations: tuple[int, ...] = (60_000, 120_000),
    extra: dict[str, bytes] | None = None,
) -> Path:
    manifest = {
        "formatVersion": 1,
        "id": course_id,
        "title": title,
        "language": language,
        "chapters": [{"id": f"c{i}", "durationMs": d} for i, d in enumerate(durations)],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("cues.json", json.dumps({"cues": []}))
        archive.writestr("audio/c0.mp3", b"ID3" + b"\0" * 64)
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return path


class FakeBuilder:
    """Synchronous stand-in for the Studio subprocess."""

    def __init__(
        self, *, fail: str | None = None, title: str = "AB-730 Grundlagen", wait: threading.Event | None = None
    ):
        self.fail = fail
        self.title = title
        self.wait = wait
        self.calls: list[tuple[str, str]] = []
        self.ui_languages: list[str] = []

    def build(
        self,
        url: str,
        language: str,
        out_dir: Path,
        progress: Callable[[ProgressUpdate], None],
        cancel: threading.Event,
        *,
        ui_language: str = "de",
    ) -> Path:
        self.calls.append((url, language))
        self.ui_languages.append(ui_language)
        progress(ProgressUpdate("crawl", 10, "Seiten laden"))
        if self.wait is not None:
            self.wait.wait(5)
        if self.fail:
            raise BuildError(self.fail)
        progress(ProgressUpdate("tts", 80, "Sprache erzeugen"))
        return write_package(out_dir / "course.clpkg", title=self.title, language=language)


def sync_spawn(target: Callable[[], None]) -> None:
    target()


@pytest.fixture
def make_service(tmp_path: Path) -> Callable[..., LearnOnTheRoadService]:
    def factory(builder: Any = None, settings: Settings | None = None, **kwargs: Any) -> LearnOnTheRoadService:
        chosen = builder or FakeBuilder()
        return LearnOnTheRoadService(
            tmp_path / "data",
            settings or Settings(),
            builder_factory=lambda: chosen,
            spawn=kwargs.pop("spawn", sync_spawn),
            **kwargs,
        )

    return factory


class FakeHandle:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.edits: list[str] = []

    def edit(self, text: str) -> None:
        self.edits.append(text)


class FakeCtx:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        self.tools: dict[str, dict[str, Any]] = {}
        self.skills: list[tuple[str, Path]] = []
        self.commands: dict[str, Any] = {}
        self.aux: list[str] = []
        self.messages: list[str] = []
        self.cards: list[tuple[dict[str, Any], str | None]] = []
        self.handle = FakeHandle()
        self.llm: Any = None

    def get_config(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, default)

    def register_tool(self, name: str, toolset: str, schema: dict[str, Any], handler: Any, **kw: Any) -> None:
        self.tools[name] = {"toolset": toolset, "schema": schema, "handler": handler, **kw}

    def register_skill(self, name: str, path: Path, description: str = "") -> None:
        self.skills.append((name, path))

    def register_command(self, name: str, handler: Any, description: str = "") -> None:
        self.commands[name] = handler

    def register_auxiliary_task(self, key: str, **kw: Any) -> None:
        if key in self.aux:
            raise ValueError("taken")
        self.aux.append(key)

    def post_message(self, text: str) -> FakeHandle:
        self.messages.append(text)
        return self.handle

    def post_card(self, card: dict[str, Any], *, session_key: str | None = None) -> dict[str, Any]:
        self.cards.append((card, session_key))
        return {"ok": True}
