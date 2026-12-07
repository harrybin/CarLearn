"""Public local package-building API shared by CLI, LAN service and integrations."""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ProgressEvent:
    """`stage` and `message_key` are stable identifiers; `message` is rendered in the UI language."""

    stage: str
    progress: int
    message: str
    completed: int = 0
    total: int = 0
    message_key: str = ""
    params: dict[str, str | int] = field(default_factory=dict)


@dataclass(frozen=True)
class BuildResult:
    package_path: Path
    sha256: str
    title: str
    language: str
    duration_ms: int
    chapter_count: int


def build_package(
    url: str,
    language: str,
    out_dir: Path,
    *,
    progress: Callable[[ProgressEvent], None] | None = None,
    cancel: threading.Event | None = None,
    model: str = "auto",
    ui_language: str | None = None,
) -> BuildResult:
    from carlearn_studio.builder import run_build

    return run_build(url, language, out_dir, progress=progress, cancel=cancel, model=model, ui_language=ui_language)
