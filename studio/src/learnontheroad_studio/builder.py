"""Composition of the public pipeline, with resumable validated chapter drafts."""

import asyncio
import hashlib
import json
import threading
import time
import zipfile
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path

import httpx
from copilot import CopilotClient
from pydantic import BaseModel

from learnontheroad_studio.allowlist import is_allowed_url
from learnontheroad_studio.copilot_client import SYSTEM, StudioCopilot, response_schema
from learnontheroad_studio.crawler import CourseSource, LearnCrawler
from learnontheroad_studio.language import validate_language, validate_voice
from learnontheroad_studio.messages import localize, resolve_ui_language
from learnontheroad_studio.models import ChapterDraft, normalize_instructions
from learnontheroad_studio.packaging import build_package as package_media
from learnontheroad_studio.packaging import retitle_package as retitle_signed
from learnontheroad_studio.packaging import validate_identity
from learnontheroad_studio.pipeline import BuildResult, ProgressEvent, validate_chapter_parallelism
from learnontheroad_studio.state import signing_key, state_directory


class ChapterDuration(BaseModel):
    durationMs: int  # noqa: N815


class VoiceMetadata(BaseModel):
    gender: str = ""


class PackageMetadata(BaseModel):
    title: str
    language: str
    chapters: list[ChapterDuration]
    examCode: str | None = None  # noqa: N815
    officialTitle: str = ""  # noqa: N815
    originalUrl: str = ""  # noqa: N815
    authoringNotes: str = ""  # noqa: N815
    voice: VoiceMetadata | None = None


def _result(path: Path) -> BuildResult:
    with zipfile.ZipFile(path) as archive:
        metadata = PackageMetadata.model_validate_json(archive.read("manifest.json"))
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return BuildResult(
        path,
        digest,
        metadata.title,
        metadata.language,
        sum(chapter.durationMs for chapter in metadata.chapters),
        len(metadata.chapters),
        metadata.examCode,
        metadata.officialTitle,
        metadata.originalUrl,
        metadata.authoringNotes,
        metadata.voice.gender if metadata.voice else "",
    )


def retitle(
    path: Path, *, title: str | None = None, exam_code: str | None = None, source_url: str | None = None
) -> BuildResult:
    retitle_signed(path, signing_key(state_directory()), title=title, exam_code=exam_code, source_url=source_url)
    return _result(path)


def resolve_identity(source: CourseSource, title: str | None, exam_code: str | None) -> tuple[str, str | None]:
    """Apply user overrides: `None` keeps the crawled value, an empty exam code removes it."""
    resolved_title = (title or "").strip() or source.official_title or source.title
    if exam_code is None:
        return resolved_title, source.exam_code
    return resolved_title, exam_code.strip().upper() or None


def run_build(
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
    chapter_parallelism = validate_chapter_parallelism(chapter_parallelism)
    language = validate_language(language)
    voice = validate_voice(voice)
    notes = normalize_instructions(instructions)
    url = url.strip()
    if len(url) > 2048 or not is_allowed_url(url):
        raise ValueError("Course source must be a Microsoft Learn HTTPS URL")
    ui = resolve_ui_language(ui_language)
    if title is not None and title.strip():
        validate_identity(title.strip(), None)
    if exam_code:
        validate_identity("x", exam_code.strip().upper())
    out_dir.mkdir(parents=True, exist_ok=True)
    root = state_directory()
    course: dict[str, str] = {}

    def report(stage: str, percentage: int, key: str, completed: int = 0, total: int = 0, **params: str | int) -> None:
        if cancel is not None and cancel.is_set():
            raise RuntimeError("Build cancelled")
        if progress is not None:
            values: dict[str, str | int] = {"completed": completed, "total": total, **course, **params}
            progress(ProgressEvent(stage, percentage, localize(key, ui, values), completed, total, key, values))

    async def create_course() -> list[ChapterDraft]:
        async with CopilotClient() as client:
            status = await client.get_auth_status()
            if not status.isAuthenticated:
                raise RuntimeError(f"Copilot authentication failed: {status.statusMessage}")
            report("crawl", 1, "crawl.discovering")
            crawl_started = time.perf_counter()
            with httpx.Client(timeout=60) as http:
                source = await asyncio.to_thread(LearnCrawler(http, language=language).crawl, url)
            if not 1 <= len(source.units) <= 100:
                raise ValueError("Course requires between one and one hundred chapters")
            course_title, course_code = resolve_identity(source, title, exam_code)
            course.update(course=course_title, examCode=course_code or "")
            report(
                "structure",
                10,
                "structure.discovered",
                total=len(source.units),
                count=len(source.units),
                phase="crawl",
                phaseCompleted=1,
                phaseTotal=1,
                elapsedMs=round((time.perf_counter() - crawl_started) * 1000),
            )
            cache = root / "drafts"
            cache.mkdir(exist_ok=True)
            semaphore = asyncio.Semaphore(chapter_parallelism)
            completed = 0
            media_completed = 0
            media_started = False
            drafts: list[Future[ChapterDraft]] = [Future() for _ in source.units]
            updates: asyncio.Queue[tuple[int, str, str, int, int, int]] = asyncio.Queue()
            loop = asyncio.get_running_loop()
            stop = threading.Event()

            def media_timing(index: int, name: str, phase: str, elapsed: int, done: int, total: int) -> None:
                loop.call_soon_threadsafe(updates.put_nowait, (index, name, phase, elapsed, done, total))

            def media_progress(done: int, total: int) -> None:
                media_timing(0, "", "chapter", 0, done, total)

            media_task = asyncio.create_task(
                asyncio.to_thread(
                    package_media,
                    source.url,
                    course_title,
                    list(zip((unit.url for unit in source.units), drafts, strict=True)),
                    out_dir / "course.clpkg",
                    signing_key(root),
                    language=language,
                    model_cache=root / "voices",
                    audio_cache=root / "audio",
                    progress=media_progress,
                    cancel=stop,
                    exam_code=course_code,
                    official_title=source.official_title or None,
                    original_url=url,
                    authoring_notes=notes,
                    chapter_parallelism=chapter_parallelism,
                    speech_processes=True,
                    timing=media_timing,
                    voice_gender=voice,
                )
            )

            def phase_progress(index: int, name: str, phase: str, elapsed: int, done: int, total: int) -> None:
                nonlocal media_completed, media_started
                if phase == "chapter":
                    media_completed = done
                elif phase not in {"draft", "crawl"}:
                    media_started = True
                stage = "media" if media_started else "structure"
                key = "media.chapter" if phase == "chapter" else f"phase.{phase}"
                report(
                    stage,
                    10 + completed * 40 // len(drafts) + media_completed * 49 // len(drafts),
                    key,
                    media_completed if media_started else completed,
                    len(drafts),
                    title=name,
                    chapter=index,
                    phase=phase,
                    elapsedMs=elapsed,
                    phaseCompleted=done,
                    phaseTotal=total,
                    etaSeconds=round(elapsed * (total - done) / done / 1000) if done else -1,
                    draftsCompleted=completed,
                    mediaCompleted=media_completed,
                )

            async def chapter(index: int) -> ChapterDraft:
                nonlocal completed
                unit = source.units[index]
                prefix = f"c{index + 1}"
                # Notes join the cache key only when given, so drafts made without notes stay valid.
                guidance = {"instructions": notes} if notes else {}
                material = json.dumps(
                    {
                        **guidance,
                        "unit": unit.text,
                        "url": unit.url,
                        "title": unit.title,
                        "skillWeight": unit.skill_weight,
                        "skillDomain": unit.skill_domain,
                        "skills": source.skills,
                        "language": language,
                        "model": model,
                        "prefix": prefix,
                        "system": SYSTEM,
                        "schema": response_schema(),
                    },
                    sort_keys=True,
                )
                path = cache / (hashlib.sha256(material.encode()).hexdigest() + ".json")
                async with semaphore:
                    started = time.perf_counter()
                    phase_progress(index + 1, unit.title, "draft", 0, 0, 1)
                    if path.exists():
                        draft = ChapterDraft.model_validate_json(path.read_text(encoding="utf-8"))
                    else:
                        draft = await StudioCopilot(client, model=model).generate(
                            unit, language, source.skills, prefix, notes
                        )
                        if cancel is not None and cancel.is_set():
                            raise RuntimeError("Build cancelled")
                        temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
                        temporary.write_text(draft.model_dump_json(), encoding="utf-8")
                        temporary.replace(path)
                    completed += 1
                    drafts[index].set_result(draft)
                    phase_progress(index + 1, unit.title, "draft", round((time.perf_counter() - started) * 1000), 1, 1)
                    return draft

            tasks = [asyncio.create_task(chapter(index)) for index in range(len(source.units))]
            try:
                pending = set(tasks)
                while pending or not media_task.done() or not updates.empty():
                    if cancel is not None and cancel.is_set():
                        raise RuntimeError("Build cancelled")
                    if media_task.done():
                        media_task.result()
                    if pending:
                        done, pending = await asyncio.wait(pending, timeout=0.1, return_when=asyncio.FIRST_COMPLETED)
                        for task in done:
                            task.result()
                    else:
                        await asyncio.sleep(0.05)
                    while not updates.empty():
                        phase_progress(*updates.get_nowait())
                await media_task
                return [task.result() for task in tasks]
            finally:
                stop.set()
                for task in tasks:
                    task.cancel()
                for draft_future in drafts:
                    draft_future.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await asyncio.gather(media_task, return_exceptions=True)

    drafts = asyncio.run(create_course())
    result = _result(out_dir / "course.clpkg")
    report("completed", 100, "completed", len(drafts), len(drafts), title=result.title)
    return result
