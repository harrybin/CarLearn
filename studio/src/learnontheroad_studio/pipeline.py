"""Public local package-building API shared by CLI, LAN service and integrations."""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from learnontheroad_studio.crawler import CourseIdentity

__all__ = [
    "BuildResult",
    "CourseIdentity",
    "ProgressEvent",
    "build_package",
    "detect_course_identity",
    "display_title",
    "retitle_package",
    "validate_chapter_parallelism",
]


def validate_chapter_parallelism(value: int) -> int:
    if type(value) is not int or not 2 <= value <= 5:
        raise ValueError("Chapter parallelism must be an integer between 2 and 5")
    return value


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
    exam_code: str | None = None
    official_title: str = ""
    original_url: str = ""
    authoring_notes: str = ""
    voice: str = ""


def display_title(title: str, exam_code: str | None) -> str:
    """User-facing course name, e.g. `GH-200 · GitHub Actions`."""
    return f"{exam_code} · {title}" if exam_code else title


def detect_course_identity(url: str, language: str) -> CourseIdentity:
    """Official title and exam code of a Learn URL; fetches only the page and robots.txt (no AI)."""
    import httpx

    from learnontheroad_studio.crawler import LearnCrawler
    from learnontheroad_studio.language import validate_language

    with httpx.Client(timeout=60) as http:
        return LearnCrawler(http, language=validate_language(language)).identify(url)


def build_package(
    url: str,
    language: str,
    out_dir: Path,
    *,
    progress: Callable[[ProgressEvent], None] | None = None,
    cancel: threading.Event | None = None,
    model: str = "auto",
    ui_language: str | None = None,
    title: str | None = None,
    exam_code: str | None = None,
    instructions: str | None = None,
    chapter_parallelism: int = 2,
    voice: str | None = None,
) -> BuildResult:
    """`title`/`exam_code` override the detected values; `None` keeps them, `exam_code=""` removes the code.

    `instructions` are optional authoring notes (max. 2000 characters) passed to the model as user guidance.
    `chapter_parallelism` limits active chapters in the overlapping AI/media stages to 2-5 (default 2).
    `voice` selects the narrator ("female" or "male"); `None` keeps the language's default voice.
    Speech uses a CPU-budgeted process pool and parallelizes original paragraphs without changing cue timing.
    """
    from learnontheroad_studio.builder import run_build

    return run_build(
        url,
        language,
        out_dir,
        progress=progress,
        cancel=cancel,
        model=model,
        ui_language=ui_language,
        title=title,
        exam_code=exam_code,
        instructions=instructions,
        chapter_parallelism=chapter_parallelism,
        voice=voice,
    )


def retitle_package(
    path: Path, *, title: str | None = None, exam_code: str | None = None, source_url: str | None = None
) -> BuildResult:
    """Rename a finished package in place and re-sign it with this Studio's key; audio stays untouched.

    `source_url` (https, <= 2048 chars) replaces the manifest `originalUrl`; "" removes it.
    """
    from learnontheroad_studio.builder import retitle

    return retitle(path, title=title, exam_code=exam_code, source_url=source_url)
