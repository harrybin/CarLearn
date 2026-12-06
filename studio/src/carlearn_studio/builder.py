"""Composition of the public pipeline, with resumable validated chapter drafts."""

import asyncio
import hashlib
import json
import threading
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx
from copilot import CopilotClient
from pydantic import BaseModel

from carlearn_studio.copilot_client import SYSTEM, StudioCopilot, response_schema
from carlearn_studio.crawler import CourseSource, LearnCrawler
from carlearn_studio.language import validate_language
from carlearn_studio.models import ChapterDraft
from carlearn_studio.packaging import build_package as package_media
from carlearn_studio.pipeline import BuildResult, ProgressEvent
from carlearn_studio.state import signing_key, state_directory


class ChapterDuration(BaseModel):
    durationMs: int  # noqa: N815


class PackageMetadata(BaseModel):
    title: str
    language: str
    chapters: list[ChapterDuration]


def run_build(
    url: str,
    language: str,
    out_dir: Path,
    *,
    progress: Callable[[ProgressEvent], None] | None = None,
    cancel: threading.Event | None = None,
    model: str = "auto",
) -> BuildResult:
    language = validate_language(language)
    out_dir.mkdir(parents=True, exist_ok=True)
    root = state_directory()

    def report(stage: str, percentage: int, message: str, completed: int = 0, total: int = 0) -> None:
        if cancel is not None and cancel.is_set():
            raise RuntimeError("Build cancelled")
        if progress is not None:
            progress(ProgressEvent(stage, percentage, message, completed, total))

    async def create_drafts() -> tuple[CourseSource, list[ChapterDraft]]:
        async with CopilotClient() as client:
            status = await client.get_auth_status()
            if not status.isAuthenticated:
                raise RuntimeError(f"Copilot authentication failed: {status.statusMessage}")
            report("crawl", 1, "Discovering Microsoft Learn units")
            with httpx.Client(timeout=60) as http:
                source = await asyncio.to_thread(LearnCrawler(http, language=language).crawl, url)
            report("structure", 10, f"{len(source.units)} units discovered", total=len(source.units))
            cache = root / "drafts"
            cache.mkdir(exist_ok=True)
            ai = StudioCopilot(client, model=model)
            semaphore = asyncio.Semaphore(2)
            completed = 0

            async def chapter(index: int) -> ChapterDraft:
                nonlocal completed
                unit = source.units[index]
                prefix = f"c{index + 1}"
                material = json.dumps(
                    {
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
                    report(
                        "structure", 10 + completed * 40 // len(source.units), unit.title, completed, len(source.units)
                    )
                    if path.exists():
                        draft = ChapterDraft.model_validate_json(path.read_text(encoding="utf-8"))
                    else:
                        draft = await ai.generate(unit, language, source.skills, prefix)
                        temporary = path.with_suffix(".tmp")
                        temporary.write_text(draft.model_dump_json(), encoding="utf-8")
                        temporary.replace(path)
                    completed += 1
                    report(
                        "structure", 10 + completed * 40 // len(source.units), unit.title, completed, len(source.units)
                    )
                    return draft

            drafts = await asyncio.gather(*(chapter(index) for index in range(len(source.units))))
            return source, list(drafts)

    source, drafts = asyncio.run(create_drafts())
    report("media", 50, "Synthesizing offline speech and rendering visuals", total=len(drafts))

    def media_progress(completed: int, total: int) -> None:
        report("media", 50 + completed * 49 // total, f"Chapter {completed}/{total}", completed, total)

    path = package_media(
        source.url,
        source.title,
        list(zip((unit.url for unit in source.units), drafts, strict=True)),
        out_dir / "course.clpkg",
        signing_key(root),
        language=language,
        model_cache=root / "voices",
        progress=media_progress,
        cancel=cancel,
    )
    with zipfile.ZipFile(path) as archive:
        metadata = PackageMetadata.model_validate_json(archive.read("manifest.json"))
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    report("completed", 100, metadata.title, len(drafts), len(drafts))
    return BuildResult(
        path,
        digest,
        metadata.title,
        metadata.language,
        sum(chapter.durationMs for chapter in metadata.chapters),
        len(metadata.chapters),
    )
