"""Facade used by the Hermes tools and the dashboard API routes."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .builder import COPILOT_TOKEN_ENV, Builder, BuildError, LlmHandler, SubprocessBuilder, default_studio_python
from .fsutil import check_id
from .jobs import JobListener, JobManager, JobRecord, Spawner, thread_spawner
from .language import SUPPORTED_LANGUAGES, LanguageError, resolve_language
from .package import Signer
from .settings import Settings
from .store import PackageRecord, PackageStore
from .urls import UrlRejectedError, validate_source_url
from .workdir import WorkdirError, WorkingDirectory

MAX_INSTRUCTIONS = 2000
# Mirrors carlearn_studio.models.normalize_instructions so bad notes fail before a build slot is used.
_MARKUP_RE = re.compile(r"<\s*[a-zA-Z/!?]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def normalize_instructions(value: object) -> str:
    """Return trimmed authoring notes or raise :class:`ServiceError`; ``None``/blank means none."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ServiceError("instructions_invalid", "Hinweise zur Erstellung müssen Text sein.")
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) > MAX_INSTRUCTIONS:
        raise ServiceError(
            "instructions_invalid", f"Hinweise zur Erstellung dürfen höchstens {MAX_INSTRUCTIONS} Zeichen haben."
        )
    if "<<<" in text or ">>>" in text or _MARKUP_RE.search(text) or _CONTROL_RE.search(text):
        raise ServiceError(
            "instructions_invalid", "Hinweise zur Erstellung dürfen kein Markup und keine Steuerzeichen enthalten."
        )
    return text


@dataclass
class ServiceError(Exception):
    code: str
    message: str
    status: int = 400

    def __str__(self) -> str:
        return self.message

    def to_dict(self) -> dict[str, Any]:
        return {"ok": False, "error": self.code, "message": self.message}


class CarLearnService:
    def __init__(
        self,
        data_dir: Path,
        settings: Settings,
        *,
        secret: Callable[[str], str | None] = lambda _name: None,
        llm: LlmHandler | None = None,
        builder_factory: Callable[[], Builder] | None = None,
        spawn: Spawner = thread_spawner,
    ) -> None:
        self.settings = settings
        self.data_dir = data_dir
        self._secret = secret
        self._llm = llm
        self.workdir = WorkingDirectory.from_setting(data_dir, settings.working_directory)
        self._store: PackageStore | None = None
        self.signer = Signer(data_dir / "keys" / "signing-ed25519.pem")
        self.jobs = JobManager(
            data_dir / "jobs",
            self._checked_store,
            self.signer,
            builder_factory or self._default_builder,
            settings.max_package_bytes,
            settings.max_concurrent_jobs,
            spawn=spawn,
            work_root=self.workdir.work,
            preflight=self._preflight,
        )

    # --- storage (possibly on a NAS; never touched in __init__ so registration survives an outage) -----

    def _checked_store(self) -> PackageStore:
        self.workdir.check()
        if self._store is None:
            try:
                self._store = PackageStore(self.workdir.packages, self.settings.quota_bytes, self.settings.max_packages)
            except OSError as exc:
                if not self.workdir.custom:
                    raise
                raise WorkdirError(
                    f"Arbeitsverzeichnis {self.workdir.root} ist nicht beschreibbar "
                    f"({exc.strerror or type(exc).__name__}). Auftrag abgebrochen."
                ) from exc
        return self._store

    @property
    def store(self) -> PackageStore:
        try:
            return self._checked_store()
        except WorkdirError as exc:
            raise _workdir_error(exc) from exc

    def _preflight(self) -> None:
        self.workdir.check(write=True)
        self._checked_store()
        self.workdir.work.mkdir(parents=True, exist_ok=True)

    def _default_builder(self) -> Builder:
        secrets: dict[str, str] = {}
        llm: LlmHandler | None = None
        if self.settings.model_backend == "copilot-sdk":
            token = self._secret("CARLEARN_COPILOT_TOKEN") or self._secret(COPILOT_TOKEN_ENV)
            if token:
                secrets[COPILOT_TOKEN_ENV] = token
        else:
            if self._llm is None:
                raise BuildError("model_backend=hermes ist in diesem Hermes-Prozess nicht verfügbar.")
            llm = self._llm
        return SubprocessBuilder(
            python=self.settings.studio_python or default_studio_python(),
            timeout_seconds=self.settings.job_timeout_minutes * 60,
            secrets=secrets,
            extra_env=self.settings.extra_env,
            llm=llm,
            studio_home=self.workdir.prepare_studio_home(),
            temp_in_workdir=self.workdir.custom,
        )

    # --- commands ------------------------------------------------------------------------------

    def create_package(
        self,
        url: str,
        language: str | None,
        *,
        origin: str,
        listener: JobListener | None = None,
        instructions: object = None,
    ) -> JobRecord:
        notes = normalize_instructions(instructions)
        try:
            clean_url = validate_source_url(url, self.settings.allowed_hosts)
        except UrlRejectedError as exc:
            raise ServiceError("url_rejected", str(exc)) from exc
        try:
            lang = resolve_language(clean_url, language)
        except LanguageError as exc:
            raise ServiceError("language_required", str(exc), status=422) from exc
        try:
            return self.jobs.start(clean_url, lang, origin, listener, original_url=url.strip(), instructions=notes)
        except WorkdirError as exc:
            raise _workdir_error(exc) from exc
        except BuildError as exc:
            raise ServiceError("busy", str(exc), status=429) from exc

    def job(self, job_id: str) -> JobRecord:
        job = self.jobs.get(_id(job_id))
        if job is None:
            raise ServiceError("not_found", "Auftrag nicht gefunden.", status=404)
        return job

    def cancel_job(self, job_id: str) -> JobRecord:
        job = self.jobs.cancel(_id(job_id))
        if job is None:
            raise ServiceError("not_found", "Auftrag nicht gefunden.", status=404)
        return job

    def packages(self) -> list[PackageRecord]:
        return self.store.records()

    def package(self, package_id: str) -> tuple[PackageRecord, Path]:
        record = self.store.get(_id(package_id))
        if record is None:
            raise ServiceError("not_found", "Lernpaket nicht gefunden.", status=404)
        return record, self.store.file_path(record.id)

    def delete_package(self, package_id: str) -> None:
        if not self.store.delete(_id(package_id)):
            raise ServiceError("not_found", "Lernpaket nicht gefunden.", status=404)

    def signing_key(self) -> dict[str, str]:
        return {
            "algorithm": "Ed25519",
            "public_key": self.signer.public_key_b64(),
            "fingerprint": self.signer.fingerprint(),
        }

    def storage(self) -> dict[str, Any]:
        """Usage of the package store; reports an unavailable working directory instead of raising."""
        try:
            usage: dict[str, Any] = self.store.usage()
        except ServiceError as exc:
            return {"count": 0, "bytes": 0, "quota_bytes": self.settings.quota_bytes, "error": exc.message}
        return usage

    def info(self) -> dict[str, Any]:
        return {
            "plugin": "carlearn",
            "api_version": 1,
            "languages": SUPPORTED_LANGUAGES,
            "allowed_hosts": list(self.settings.allowed_hosts),
            "storage": self.storage(),
            "signing_key": self.signing_key(),
        }

    def housekeeping(self) -> None:
        self.jobs.cleanup()
        # Working directory unavailable: nothing to sweep, and never fall back to local storage.
        with contextlib.suppress(ServiceError):
            self.store.sweep_orphans()


def _id(value: str) -> str:
    try:
        return check_id(value)
    except ValueError as exc:
        raise ServiceError("invalid_id", "Ungültige ID.", status=404) from exc


def _workdir_error(exc: WorkdirError) -> ServiceError:
    return ServiceError("workdir_unavailable", str(exc), status=503)


def package_to_api(record: PackageRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "courseId": record.course_id,
        "title": record.title,
        "language": record.language,
        "durationMs": record.duration_ms,
        "chapterCount": record.chapter_count,
        "size": record.size,
        "sha256": record.sha256,
        "sourceUrl": record.source_url,
        "createdAt": int(record.created_at * 1000),
    }


def job_to_api(job: JobRecord) -> dict[str, Any]:
    return {
        "id": job.id,
        "url": job.url,
        "language": job.language,
        "origin": job.origin,
        "state": job.state,
        "stage": job.stage,
        "progress": job.progress,
        "message": job.message,
        "packageId": job.package_id,
        "title": job.title,
        "durationMs": job.duration_ms,
        "error": job.error,
        "originalUrl": job.original_url or job.url,
        "instructions": job.instructions,
        "createdAt": int(job.created_at * 1000),
        "updatedAt": int(job.updated_at * 1000),
    }


def format_duration(ms: int | None) -> str:
    minutes = max(1, round((ms or 0) / 60000)) if ms else 0
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"
