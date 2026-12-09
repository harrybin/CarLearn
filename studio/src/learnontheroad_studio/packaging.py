"""Build signed v1 packages from validated chapter drafts and local media."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import threading
import time
import uuid
import zipfile
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from learnontheroad_studio.allowlist import is_allowed_url
from learnontheroad_studio.media import (
    PhaseProgress,
    Voice,
    cached_synthesize_chapter,
    load_voice,
    synthesize_chapter,
    voice_option,
)
from learnontheroad_studio.models import ChapterDraft, normalize_instructions, safe_text
from learnontheroad_studio.renderer import render_cover, render_drive, render_phone
from learnontheroad_studio.speech_pool import SpeechPool, default_speech_workers


def public_key_base64(private_key: Ed25519PrivateKey) -> str:
    raw = private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode("ascii")


def protect_private_file(path: Path) -> None:
    if sys.platform != "win32":
        path.chmod(0o600)
        return
    import ctypes
    from ctypes import wintypes

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    convert = advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    convert.restype = wintypes.BOOL
    set_security = advapi.SetFileSecurityW
    set_security.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
    set_security.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    descriptor = ctypes.c_void_p()
    # Protected DACL: SYSTEM and the file's owner only, no inherited group access.
    if not convert("D:P(A;;FA;;;SY)(A;;FA;;;OW)", 1, ctypes.byref(descriptor), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not set_security(str(path.resolve()), 0x80000004, descriptor):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.LocalFree(descriptor)


def load_or_create_signing_key(path: Path) -> Ed25519PrivateKey:
    """Persist a raw Ed25519 key exclusively, without ever overwriting an identity.

    POSIX permissions are owner-only. Windows files receive a protected owner/
    SYSTEM DACL before secret bytes are written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Signing key must not be a symbolic link")
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        if os.name != "nt" and path.stat().st_mode & 0o077:
            raise ValueError("Signing key permissions must be owner-only") from None
        protect_private_file(path)
        return Ed25519PrivateKey.from_private_bytes(path.read_bytes())
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    try:
        with os.fdopen(descriptor, "wb") as target:
            protect_private_file(path)
            target.write(raw)
            target.flush()
            os.fsync(target.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return key


def _json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


EXAM_CODE_PATTERN = re.compile(r"[A-Z]{2,5}-\d{2,4}")


@dataclass
class _ChapterMedia:
    files: dict[str, bytes]
    chapter: dict[str, Any]
    visuals: list[dict[str, Any]]
    cues: list[dict[str, str | int]]


class _WorkerVoice(threading.local):
    def __init__(self) -> None:
        self.voice: Voice | None = None


def validate_identity(title: str, exam_code: str | None, official_title: str | None = None) -> None:
    safe_text(title)
    if not title.strip() or len(title) > 200:
        raise ValueError("Course requires a short, non-empty title")
    if exam_code is not None and not EXAM_CODE_PATTERN.fullmatch(exam_code):
        raise ValueError("Exam code must look like GH-200 or AB-730")
    if official_title is not None:
        safe_text(official_title)
        if len(official_title) > 200:
            raise ValueError("Official title is too long")


def _write_package(output: Path, manifest: bytes, files: dict[str, bytes], private_key: Ed25519PrivateKey) -> None:
    signature = base64.b64encode(private_key.sign(hashlib.sha256(manifest).digest()))
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.with_name(output.name + f".{uuid.uuid4().hex}.partial")
    try:
        with staging.open("xb") as target:
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as package:
                package.writestr("manifest.json", manifest)
                package.writestr("signature.ed25519", signature)
                for path, content in sorted(files.items()):
                    compression = zipfile.ZIP_STORED if path.endswith((".png", ".mp3")) else zipfile.ZIP_DEFLATED
                    package.writestr(path, content, compress_type=compression)
            target.flush()
            os.fsync(target.fileno())
        staging.replace(output)
    finally:
        staging.unlink(missing_ok=True)


def validate_original_url(url: str) -> str:
    """Return a trimmed original URL accepted by the app (https, <= 2048 chars, no unsafe characters)."""
    url = url.strip()
    parts = urlsplit(url)
    if (
        len(url) > 2048
        or parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or any(char.isspace() or ord(char) < 32 or ord(char) == 127 or char in "\"'<>\\`" for char in url)
    ):
        raise ValueError("Original URL must be an https URL of at most 2048 characters")
    return url


def retitle_package(
    path: Path,
    private_key: Ed25519PrivateKey,
    *,
    title: str | None = None,
    exam_code: str | None = None,
    source_url: str | None = None,
) -> dict[str, Any]:
    """Rename a package signed by `private_key` without re-producing audio.

    `None` keeps a value, an empty exam code or source URL removes it. The cover is re-rendered, the
    manifest re-hashed and re-signed, and the file replaced atomically. Returns the manifest.
    """
    with zipfile.ZipFile(path) as archive:
        manifest_bytes = archive.read("manifest.json")
        signature = base64.b64decode(archive.read("signature.ed25519"), validate=True)
        try:
            private_key.public_key().verify(signature, hashlib.sha256(manifest_bytes).digest())
        except InvalidSignature:
            raise ValueError("Package was not signed by this Studio and cannot be renamed") from None
        files = {
            name: archive.read(name)
            for name in archive.namelist()
            if name not in {"manifest.json", "signature.ed25519"}
        }
    manifest: dict[str, Any] = json.loads(manifest_bytes)
    new_title = manifest["title"] if title is None else title.strip()
    current_code = manifest.get("examCode")
    new_code = current_code if exam_code is None else (exam_code.strip().upper() or None)
    validate_identity(new_title, new_code)
    if source_url is not None:
        if source_url.strip():
            manifest["originalUrl"] = validate_original_url(source_url)
        else:
            manifest.pop("originalUrl", None)
    manifest["title"] = new_title
    if new_code is None:
        manifest.pop("examCode", None)
    else:
        manifest["examCode"] = new_code
    cover = manifest.get("cover")
    if isinstance(cover, str) and cover in files:
        files[cover] = render_cover(new_title, new_code)
        manifest["files"][cover] = hashlib.sha256(files[cover]).hexdigest()
    _write_package(path, _json(manifest), files, private_key)
    return manifest


def build_package(
    source_url: str,
    title: str,
    chapters: Sequence[tuple[str, ChapterDraft | Future[ChapterDraft]]],
    output: Path,
    private_key: Ed25519PrivateKey,
    *,
    voice: Voice | None = None,
    model_cache: Path | None = None,
    language: str = "de",
    progress: Callable[[int, int], None] | None = None,
    cancel: threading.Event | None = None,
    audio_cache: Path | None = None,
    exam_code: str | None = None,
    official_title: str | None = None,
    original_url: str | None = None,
    authoring_notes: str = "",
    chapter_parallelism: int = 1,
    speech_processes: bool = False,
    timing: Callable[[int, str, str, int, int, int], None] | None = None,
    voice_gender: str | None = None,
) -> Path:
    """Generate a signed .clpkg; genuine unit URLs stay on chapters, timed segments and visuals.

    IDs from individual chapter drafts are namespaced by chapter index so the
    language model may safely reuse its local segment/node/visual identifiers.
    The low-level default stays sequential for injected voices; the public
    pipeline supplies futures so media can overlap drafting. Production uses a
    job-owned speech process pool; injected voices retain the sequential path.
    """
    if not is_allowed_url(source_url):
        raise ValueError("Course source must be a Microsoft Learn HTTPS URL")
    if language not in {"de", "en", "de-DE", "en-US"}:
        raise ValueError("Supported speech languages are de and en")
    narrator = voice_option(language, voice_gender)
    validate_identity(title, exam_code, official_title or None)
    if original_url is not None and (not is_allowed_url(original_url) or len(original_url) > 2048):
        raise ValueError("Original URL must be a Microsoft Learn HTTPS URL")
    authoring_notes = normalize_instructions(authoring_notes)
    if not chapters or len(chapters) > 100:
        raise ValueError("Course requires between one and one hundred chapters")
    validated: list[tuple[str, ChapterDraft | Future[ChapterDraft]]] = []
    for unit_url, draft in chapters:
        if not is_allowed_url(unit_url):
            raise ValueError("Unit source must be a Microsoft Learn HTTPS URL")
        try:
            unit_url = validate_original_url(unit_url)
        except ValueError as exc:
            raise ValueError("Unit source must be a plain HTTPS URL of at most 2048 characters") from exc
        validated.append(
            (unit_url, draft if isinstance(draft, Future) else ChapterDraft.model_validate(draft.model_dump()))
        )
    if type(chapter_parallelism) is not int or not 1 <= chapter_parallelism <= 5:
        raise ValueError("Chapter parallelism must be an integer between 1 and 5")
    if voice is not None and chapter_parallelism > 1:
        raise ValueError("Parallel media requires worker-owned voices, not an injected shared voice")
    if speech_processes and voice is not None:
        raise ValueError("Process synthesis requires worker-owned voices, not an injected shared voice")
    if voice is None and model_cache is None:
        raise ValueError("A model_cache directory or an injected voice is required")
    stop = threading.Event()
    worker = _WorkerVoice()
    speech = (
        SpeechPool(model_cache, language, default_speech_workers(chapter_parallelism), stop, gender=narrator.gender)
        if speech_processes and model_cache is not None
        else None
    )

    def check_cancelled() -> None:
        if stop.is_set() or (cancel is not None and cancel.is_set()):
            raise InterruptedError("Package generation cancelled")

    def create_media(index: int, unit_url: str, pending_draft: ChapterDraft | Future[ChapterDraft]) -> _ChapterMedia:
        check_cancelled()
        if isinstance(pending_draft, Future):
            while True:
                check_cancelled()
                try:
                    draft = pending_draft.result(timeout=0.1)
                    break
                except TimeoutError:
                    if pending_draft.done():
                        raise
                    continue
        else:
            draft = pending_draft
        draft = ChapterDraft.model_validate(draft.model_dump())
        phase: PhaseProgress | None = None
        if timing is not None:

            def phase(name: str, elapsed: int, completed: int, total: int) -> None:
                timing(index, draft.title, name, elapsed, completed, total)

        if worker.voice is None:
            if speech is not None:
                worker.voice = speech
            elif voice is not None:
                worker.voice = voice
            elif model_cache is not None:
                worker.voice = load_voice(model_cache, language, gender=narrator.gender)
            else:
                raise ValueError("A model_cache directory or an injected voice is required")
        check_cancelled()
        chapter_voice = worker.voice
        files: dict[str, bytes] = {}
        visuals: list[dict[str, Any]] = []
        chapter_id = f"c{index}"
        # Sequential IDs avoid overflowing the manifest's 64-character limit.
        segment_ids = {segment.segmentId: f"{chapter_id}-s{i}" for i, segment in enumerate(draft.segments, start=1)}
        data = draft.model_dump()
        for segment in data["segments"]:
            segment["segmentId"] = segment_ids[segment["segmentId"]]
        for visual_index, visual in enumerate(data["visuals"], start=1):
            visual["id"] = f"{chapter_id}-v{visual_index}"
            visual["segmentIds"] = [segment_ids[identifier] for identifier in visual["segmentIds"]]
        chapter = ChapterDraft.model_validate(data)
        if audio_cache is None:
            audio = synthesize_chapter(
                chapter_voice,
                chapter,
                language=language,
                cancel=stop,
                batch=speech.generate_many if speech is not None else None,
                timing=phase,
            )
        else:
            audio = cached_synthesize_chapter(
                chapter_voice,
                chapter,
                audio_cache,
                language=language,
                cancel=stop,
                batch=speech.generate_many if speech is not None else None,
                timing=phase,
                gender=narrator.gender,
            )
        audio_path = f"chapters/{chapter_id}.mp3"
        files[audio_path] = audio.mp3
        manifest_chapter = {
            "id": chapter_id,
            "title": chapter.title,
            "audio": audio_path,
            "durationMs": audio.duration_ms,
            "segments": [{**segment.as_manifest(), "sourceUrl": unit_url} for segment in audio.segments],
            "keyTakeaways": chapter.keyTakeaways,
            "sourceUrl": unit_url,
        }
        by_id = {segment.id: segment for segment in audio.segments}
        chapter_cues: list[dict[str, str | int]] = []
        started = time.perf_counter()
        for visual_index, visual in enumerate(chapter.visuals, start=1):
            check_cancelled()
            image_path = f"visuals/{visual.id}.png"
            drive_path = f"visuals/{visual.id}_drive.png"
            files[image_path] = render_phone(visual)
            files[drive_path] = render_drive(visual)
            visuals.append(
                {
                    "id": visual.id,
                    "kind": visual.kind,
                    "title": visual.title,
                    "image": image_path,
                    "drivingImage": drive_path,
                    "caption": visual.caption,
                    "segmentIds": visual.segmentIds,
                    "sourceUrl": unit_url,
                }
            )
            referenced = [by_id[identifier] for identifier in visual.segmentIds]
            chapter_cues.append(
                {
                    "visualId": visual.id,
                    "startMs": min(segment.start_ms for segment in referenced),
                    "endMs": max(segment.end_ms for segment in referenced),
                }
            )
            if phase is not None:
                phase("visuals", round((time.perf_counter() - started) * 1000), visual_index, len(chapter.visuals))
        check_cancelled()
        return _ChapterMedia(
            files, manifest_chapter, visuals, sorted(chapter_cues, key=lambda cue: int(cue["startMs"]))
        )

    results: dict[int, _ChapterMedia] = {}
    worker_count = min(chapter_parallelism, len(validated))
    executor = ThreadPoolExecutor(max_workers=worker_count)
    remaining = iter(enumerate(validated, start=1))
    futures = {}
    try:
        for _ in range(worker_count):
            index, (unit_url, draft) = next(remaining)
            futures[executor.submit(create_media, index, unit_url, draft)] = index
        while futures:
            check_cancelled()
            done, _ = wait(futures, timeout=0.1, return_when=FIRST_COMPLETED)
            for future in done:
                results[futures.pop(future)] = future.result()
                if progress is not None:
                    progress(len(results), len(validated))
            check_cancelled()
            for _ in done:
                item = next(remaining, None)
                if item is not None:
                    index, (unit_url, draft) = item
                    futures[executor.submit(create_media, index, unit_url, draft)] = index
        check_cancelled()
    finally:
        stop.set()
        executor.shutdown(wait=True, cancel_futures=True)
        if speech is not None:
            speech.close()

    started = time.perf_counter()
    if timing is not None:
        timing(0, title, "packaging", 0, 0, 1)
    files = {}
    manifest_chapters: list[dict[str, Any]] = []
    manifest_visuals: list[dict[str, Any]] = []
    cues: dict[str, list[dict[str, str | int]]] = {}
    for index in sorted(results):
        result = results[index]
        files.update(result.files)
        manifest_chapters.append(result.chapter)
        manifest_visuals.extend(result.visuals)
        cues[f"c{index}"] = result.cues
    files["visuals/cover.png"] = render_cover(title, exam_code)
    files["cues.json"] = _json({"chapters": cues})
    identity: dict[str, str] = {}
    if exam_code:
        identity["examCode"] = exam_code
    if official_title:
        identity["officialTitle"] = official_title
    if original_url:
        identity["originalUrl"] = original_url
    if authoring_notes:
        identity["authoringNotes"] = authoring_notes
    manifest = _json(
        {
            "formatVersion": 1,
            "id": "learn-" + hashlib.sha256(source_url.encode("utf-8")).hexdigest()[:24],
            "title": title,
            **identity,
            "subtitle": "Microsoft Learn · Hörkurs"
            if language in {"de", "de-DE"}
            else "Microsoft Learn · Audio course",
            "language": "de-DE" if language in {"de", "de-DE"} else "en-US",
            "version": "1.0.0",
            "source": {
                "url": source_url,
                "title": title,
                "license": "CC BY 4.0",
                "attribution": "Microsoft Learn",
            },
            "voice": narrator.as_manifest(),
            "cover": "visuals/cover.png",
            "chapters": manifest_chapters,
            "visuals": manifest_visuals,
            "files": {path: hashlib.sha256(content).hexdigest() for path, content in sorted(files.items())},
        }
    )
    if len(manifest) > 4 * 1024 * 1024 or len(files["cues.json"]) > 4 * 1024 * 1024:
        raise ValueError("Package metadata exceeds the v1 JSON size limit")
    if len(files) + 2 > 2000 or any(len(content) > 200 * 1024 * 1024 for content in files.values()):
        raise ValueError("Package exceeds the v1 entry limits")
    if sum(map(len, files.values())) + len(manifest) > 1024 * 1024 * 1024:
        raise ValueError("Package exceeds the v1 total size limit")
    if cancel is not None and cancel.is_set():
        raise InterruptedError("Package generation cancelled")
    _write_package(output, manifest, files, private_key)
    if timing is not None:
        timing(0, title, "packaging", round((time.perf_counter() - started) * 1000), 1, 1)
    return output
