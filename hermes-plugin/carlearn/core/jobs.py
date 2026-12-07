"""Background build jobs with file-backed state shared between gateway and dashboard processes."""

from __future__ import annotations

import contextlib
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from .builder import BuildCancelledError, Builder, BuildError, ProgressUpdate, redact
from .fsutil import check_id, file_lock, new_id, read_json, write_json_atomic
from .package import PackageError, Signer, inspect_package
from .store import PackageRecord, PackageStore

ACTIVE_STATES = frozenset({"queued", "running"})
FINAL_STATES = frozenset({"succeeded", "failed", "cancelled"})
HEARTBEAT_SECONDS = 15.0
STALE_SECONDS = 180.0
KEEP_JOBS_SECONDS = 7 * 24 * 3600.0
MAX_ACTIVE_JOBS = 5


@dataclass(frozen=True)
class JobRecord:
    id: str
    url: str
    language: str
    origin: str
    state: str
    stage: str
    progress: int
    message: str
    created_at: float
    updated_at: float
    package_id: str | None = None
    title: str | None = None
    duration_ms: int | None = None
    error: str | None = None
    original_url: str = ""
    instructions: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> JobRecord | None:
        try:
            return cls(
                id=check_id(data["id"]),
                url=str(data["url"]),
                language=str(data["language"]),
                origin=str(data["origin"]),
                state=str(data["state"]),
                stage=str(data["stage"]),
                progress=int(data["progress"]),
                message=str(data["message"]),
                created_at=float(data["created_at"]),
                updated_at=float(data["updated_at"]),
                package_id=_opt_str(data.get("package_id")),
                title=_opt_str(data.get("title")),
                duration_ms=int(data["duration_ms"]) if data.get("duration_ms") is not None else None,
                error=_opt_str(data.get("error")),
                original_url=str(data.get("original_url") or ""),
                instructions=str(data.get("instructions") or ""),
            )
        except (KeyError, TypeError, ValueError):
            return None


JobListener = Callable[[JobRecord], None]
Spawner = Callable[[Callable[[], None]], None]


def thread_spawner(target: Callable[[], None]) -> None:
    threading.Thread(target=target, name="carlearn-job", daemon=True).start()


class JobManager:
    def __init__(
        self,
        root: Path,
        store: PackageStore | Callable[[], PackageStore],
        signer: Signer,
        builder_factory: Callable[[], Builder],
        max_package_bytes: int,
        max_concurrent: int = 1,
        spawn: Spawner = thread_spawner,
        clock: Callable[[], float] = time.time,
        *,
        work_root: Path | None = None,
        preflight: Callable[[], None] = lambda: None,
    ) -> None:
        """``root`` holds the small job state; ``work_root`` the large build workspaces (may be a NAS).

        ``store`` may be a callable so storage on a NAS is only touched (and checked) when needed.
        ``preflight`` must raise (e.g. ``WorkdirError``) if large files cannot be written right now.
        """
        self.root = root
        self.work_root = work_root or root / "work"
        root.mkdir(parents=True, exist_ok=True)
        self._store = store
        self.preflight = preflight
        self.signer = signer
        self.builder_factory = builder_factory
        self.max_package_bytes = max_package_bytes
        self.spawn = spawn
        self.clock = clock
        self._slots = _Slots(max_concurrent)
        self._lock_path = root / ".lock"
        self._state_lock = root / ".state.lock"

    @property
    def store(self) -> PackageStore:
        return self._store if isinstance(self._store, PackageStore) else self._store()

    # --- persistence -------------------------------------------------------------------------

    def _path(self, job_id: str) -> Path:
        return self.root / f"{check_id(job_id)}.json"

    def _cancel_marker(self, job_id: str) -> Path:
        return self.root / f"{check_id(job_id)}.cancel"

    def _save(self, job: JobRecord) -> JobRecord:
        write_json_atomic(self._path(job.id), job.to_dict())
        return job

    def _update(self, job: JobRecord, **changes: Any) -> JobRecord:
        """Read-modify-write under a lock so a heartbeat can never resurrect a finished job."""
        with file_lock(self._state_lock):
            current = self._load(job.id) or job
            if current.state in FINAL_STATES and changes.get("state") not in FINAL_STATES:
                return current
            return self._save(replace(current, updated_at=self.clock(), **changes))

    def _load(self, job_id: str) -> JobRecord | None:
        data = read_json(self._path(job_id))
        return JobRecord.from_dict(data) if data else None

    def get(self, job_id: str) -> JobRecord | None:
        job = self._load(job_id)
        if job is not None and job.state in ACTIVE_STATES and self.clock() - job.updated_at > STALE_SECONDS:
            with file_lock(self._state_lock):
                job = self._load(job_id)
                if job is not None and job.state in ACTIVE_STATES and self.clock() - job.updated_at > STALE_SECONDS:
                    job = self._save(
                        replace(job, state="failed", error="Der Auftrag wurde unterbrochen (Hermes neu gestartet?).")
                    )
        return job

    def recent(self, limit: int = 20) -> list[JobRecord]:
        jobs = []
        for path in self.root.glob("*.json"):
            job = self.get(path.stem) if _is_id(path.stem) else None
            if job is not None:
                jobs.append(job)
        return sorted(jobs, key=lambda j: j.created_at, reverse=True)[:limit]

    def cleanup(self) -> None:
        now = self.clock()
        for job in self.recent(limit=10_000):
            if job.state in FINAL_STATES and now - job.updated_at > KEEP_JOBS_SECONDS:
                self._path(job.id).unlink(missing_ok=True)
                self._cancel_marker(job.id).unlink(missing_ok=True)
        if self.work_root.is_dir():
            for work in self.work_root.iterdir():
                owner = self.get(work.name) if _is_id(work.name) else None
                if owner is None or owner.state in FINAL_STATES:
                    shutil.rmtree(work, ignore_errors=True)

    # --- lifecycle ---------------------------------------------------------------------------

    def start(
        self,
        url: str,
        language: str,
        origin: str,
        listener: JobListener | None = None,
        *,
        original_url: str = "",
        instructions: str = "",
    ) -> JobRecord:
        self.preflight()
        with file_lock(self._lock_path):
            active = [j for j in self.recent(limit=1000) if j.state in ACTIVE_STATES]
            if len(active) >= MAX_ACTIVE_JOBS:
                raise BuildError("Es laufen bereits zu viele Aufträge. Bitte später erneut versuchen.")
            now = self.clock()
            job = self._save(
                JobRecord(
                    id=new_id(),
                    url=url,
                    language=language,
                    origin=origin,
                    state="queued",
                    stage="queued",
                    progress=0,
                    message="Wartet auf einen freien Build-Platz.",
                    created_at=now,
                    updated_at=now,
                    original_url=original_url,
                    instructions=instructions,
                )
            )
        self.spawn(lambda: self._run(job, listener))
        return job

    def cancel(self, job_id: str) -> JobRecord | None:
        job = self.get(job_id)
        if job is None or job.state in FINAL_STATES:
            return job
        self._cancel_marker(job_id).touch()
        return job

    def _run(self, job: JobRecord, listener: JobListener | None) -> None:
        def notify(record: JobRecord) -> None:
            if listener is not None:
                with contextlib.suppress(Exception):
                    listener(record)

        cancel = threading.Event()
        done = threading.Event()
        threading.Thread(target=self._heartbeat, args=(job.id, cancel, done), daemon=True).start()
        work = self.work_root / job.id
        try:
            with self._slots:
                if cancel.is_set():
                    raise BuildCancelledError("Abgebrochen.")
                self.preflight()  # the share may have gone away while the job was queued
                job = self._update(job, state="running", stage="start", message="Build gestartet.")
                notify(job)
                job = self._build(job, work, cancel, notify)
        except BuildCancelledError:
            job = self._update(job, state="cancelled", message="Abgebrochen.", error=None)
        except (BuildError, PackageError, OSError, ValueError) as exc:
            job = self._update(job, state="failed", message="Fehlgeschlagen.", error=redact(str(exc))[:1000])
        except Exception as exc:  # last line of defence: a job thread must never die silently
            job = self._update(job, state="failed", message="Fehlgeschlagen.", error=f"Interner Fehler: {exc}"[:500])
        finally:
            done.set()
            shutil.rmtree(work, ignore_errors=True)
            self._cancel_marker(job.id).unlink(missing_ok=True)
        notify(job)

    def _build(
        self, job: JobRecord, work: Path, cancel: threading.Event, notify: Callable[[JobRecord], None]
    ) -> JobRecord:
        current = [job]

        def on_progress(update: ProgressUpdate) -> None:
            current[0] = self._update(current[0], stage=update.stage, progress=update.progress, message=update.message)
            notify(current[0])

        # Studio stores the URL it receives unchanged as `originalUrl`; it was validated by the SSRF guard.
        source = job.original_url or job.url
        extra: dict[str, Any] = {"instructions": job.instructions} if job.instructions else {}
        built = self.builder_factory().build(source, job.language, work / "out", on_progress, cancel, **extra)
        if cancel.is_set():
            raise BuildCancelledError("Abgebrochen.")
        info = inspect_package(built, self.max_package_bytes)
        staged = self.store.root / f".{job.id}.staged.tmp"
        try:
            sha = self.signer.sign_package(built, staged)
            record = PackageRecord(
                id=job.id,
                course_id=info.course_id,
                title=info.title,
                language=info.language or job.language,
                duration_ms=info.duration_ms,
                chapter_count=info.chapter_count,
                size=staged.stat().st_size,
                sha256=sha,
                source_url=job.url,
                created_at=self.clock(),
            )
            self.store.add(job.id, staged, record)
        finally:
            staged.unlink(missing_ok=True)
        return self._update(
            current[0],
            state="succeeded",
            stage="done",
            progress=100,
            message="In CarLearn verfügbar.",
            package_id=job.id,
            title=info.title,
            duration_ms=info.duration_ms,
            error=None,
        )

    def _heartbeat(self, job_id: str, cancel: threading.Event, done: threading.Event) -> None:
        last = 0.0
        while not done.wait(1.0):
            if self._cancel_marker(job_id).exists():
                cancel.set()
            now = time.monotonic()
            if now - last >= HEARTBEAT_SECONDS:
                last = now
                job = self._load(job_id)
                if job is not None and job.state in ACTIVE_STATES:
                    self._update(job)


class _Slots:
    """Process-wide build slots (a build is CPU and memory heavy on a Raspberry Pi)."""

    _semaphores: dict[int, threading.BoundedSemaphore] = {}  # noqa: RUF012 - intentional shared registry
    _guard = threading.Lock()

    def __init__(self, size: int) -> None:
        with self._guard:
            self._semaphore = self._semaphores.setdefault(size, threading.BoundedSemaphore(size))

    def __enter__(self) -> None:
        self._semaphore.acquire()

    def __exit__(self, *_: object) -> None:
        self._semaphore.release()


def _is_id(value: str) -> bool:
    try:
        check_id(value)
    except ValueError:
        return False
    return True


def _opt_str(value: Any) -> str | None:
    return None if value is None else str(value)
