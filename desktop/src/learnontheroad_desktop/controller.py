"""Persistent jobs and a deliberately narrow desktop bridge."""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import psutil
from learnontheroad_studio.allowlist import is_allowed_url
from learnontheroad_studio.pipeline import validate_chapter_parallelism
from learnontheroad_studio.state import signing_key

from learnontheroad_desktop import credentials, i18n
from learnontheroad_desktop.i18n import language as current_language
from learnontheroad_desktop.i18n import read_setting, resolve, set_language, tr, write_setting
from learnontheroad_desktop.network import candidate_hosts
from learnontheroad_desktop.pairing import PairingServer
from learnontheroad_desktop.preview import VerifiedPackage, chapter_media, outline
from learnontheroad_desktop.updater import Updater
from learnontheroad_desktop.worker import safe_message

ACTIVE = {"running", "cancelling"}
EXAM_CODE = re.compile(r"[A-Z]{2,5}-\d{2,4}")
OUTBOX = {"waiting", "transferring", "sent"}
MAX_INSTRUCTIONS = 2000


def display_title(value: str) -> str:
    """Titles come from crawled web content; keep them single-line and short for the UI."""
    return " ".join(safe_message(value).split())[:200]


def validate_title(value: str | None) -> str | None:
    """None or blank means "use the detected official title"."""
    if value is None:
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in value.replace("\t", " ")):
        raise ValueError(tr("title.control"))
    value = " ".join(value.split())
    if len(value) > 200:
        raise ValueError(tr("title.length"))
    return value or None


def validate_exam_code(value: str | None) -> str | None:
    """None keeps the detected code, an empty string removes it."""
    if value is None:
        return None
    value = value.strip().upper()
    if value and not EXAM_CODE.fullmatch(value):
        raise ValueError(tr("code.format"))
    return value


def validate_instructions(value: str | None) -> str:
    """Free-text authoring hints for the AI; multi-line, no other control characters."""
    if value is None:
        return ""
    value = value.replace("\r\n", "\n").strip()
    if any((ord(char) < 32 and char not in "\n\t") or ord(char) == 127 for char in value):
        raise ValueError(tr("notes.control"))
    if len(value) > MAX_INSTRUCTIONS:
        raise ValueError(tr("notes.length", max=MAX_INSTRUCTIONS))
    if "<<<" in value or ">>>" in value or re.search(r"<\s*/?\s*[A-Za-z!?]|```", value):
        raise ValueError(tr("notes.markup"))
    return value


def validate_source_url(value: str) -> str:
    """Same rule as Studio `retitle_package` and the Android manifest parser: https only, plain characters."""
    value = value.strip()
    parsed = urlparse(value)
    if (
        len(value) > 2048
        or parsed.scheme != "https"
        or not parsed.hostname
        or any(char.isspace() or ord(char) < 32 or ord(char) == 127 or char in "\"'<>\\`" for char in value)
    ):
        raise ValueError(tr("url.invalid"))
    return value


def close_allowed(active_title: str | None, ask: Callable[[str], bool]) -> bool:
    """Closing stops a running production, so it needs an explicit yes."""
    if active_title is None:
        return True
    return ask(tr("close.prompt", title=active_title))


def desktop_home() -> Path:
    configured = os.environ.get("CARLEARN_DESKTOP_HOME")
    if configured:
        return Path(configured)
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CarLearnStudio"


def worker_command(*args: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    return [sys.executable, "-m", "learnontheroad_desktop", *args]


def validate_request(url: str, language: str) -> tuple[str, str]:
    url = url.strip()
    if len(url) > 2048 or not is_allowed_url(url):
        raise ValueError(tr("request.url"))
    if language not in {"de", "en"}:
        raise ValueError(tr("request.language"))
    return url, language


VOICES = ("female", "male")
DEFAULT_VOICES = {"de": "male", "en": "female"}


def validate_voice(voice: str | None, language: str) -> str:
    """Narrator gender; empty selects the language's original default voice."""
    if voice is None or voice == "":
        return DEFAULT_VOICES[language]
    if voice not in VOICES:
        raise ValueError(tr("request.voice"))
    return voice


def terminate_worker(process: subprocess.Popen[str]) -> None:
    """Terminate only this worker tree, including launcher, SDK and speech-pool children."""
    try:
        parent = psutil.Process(process.pid)
        descendants = parent.children(recursive=True)
    except psutil.NoSuchProcess:
        return
    for child in reversed(descendants):
        try:
            child.terminate()
        except psutil.NoSuchProcess:
            continue
    with suppress(psutil.NoSuchProcess):
        parent.terminate()
    _, alive = psutil.wait_procs([*descendants, parent], timeout=5)
    for child in alive:
        try:
            child.kill()
        except psutil.NoSuchProcess:
            continue


class Controller:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or desktop_home()
        self.jobs_root = self.root / "desktop-jobs"
        self.jobs_root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._pairing: PairingServer | None = None
        self._closing = False
        self.updater = Updater(self.root)
        self.request_exit: Callable[[], None] | None = None
        self._jobs: dict[str, dict[str, Any]] = {}
        self._logs: list[str] = []
        self._phone: dict[str, Any] = self._load_phone()
        self._language_setting = read_setting(self.root)
        set_language(resolve(self._language_setting))
        for path in sorted(self.jobs_root.glob("*/status.json")):
            job = json.loads(path.read_text(encoding="utf-8"))
            if job["id"] != path.parent.name or not re.fullmatch(r"[a-f0-9]{32}", job["id"]):
                raise ValueError("Invalid job identity in desktop state")
            if job["status"] in ACTIVE:
                job.update(
                    status="interrupted",
                    message=tr("job.interrupted"),
                )
                self._save(job)
            if job["status"] == "completed" and not (path.parent / "course.clpkg").is_file():
                job.update(status="failed", message=tr("job.packageMissing"))
                self._save(job)
            delivery = job.get("delivery")
            if isinstance(delivery, dict) and delivery.get("state") == "transferring":
                # Sharing is off after a restart; the course stays offered for the next send.
                job["delivery"] = {**delivery, "state": "waiting", "progress": 0}
                self._save(job)
            self._jobs[job["id"]] = job

    def _load_phone(self) -> dict[str, Any]:
        """Non-secret record of the paired phone; the access token itself stays in Studio's protected file."""
        path = self.root / "phone.json"
        try:
            phone = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return phone if isinstance(phone, dict) and isinstance(phone.get("pairedAt"), str) else {}

    def _store_phone(self) -> None:
        path = self.root / "phone.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self._phone, ensure_ascii=True), encoding="utf-8")
        temporary.replace(path)

    def has_active_job(self) -> str | None:
        """Title of the running production, used to confirm closing the app."""
        with self._lock:
            for job in self._jobs.values():
                if job["status"] in ACTIVE:
                    return str(job.get("courseTitle") or job.get("title") or tr("job.defaultTitle"))
            return None

    def _save(self, job: dict[str, Any]) -> None:
        path = self.jobs_root / job["id"] / "status.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(job, ensure_ascii=True), encoding="utf-8")
        # Virus scanners, indexers or readers may briefly hold the target open on Windows.
        for attempt in range(20):
            try:
                temporary.replace(path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)

    def _log(self, message: str) -> None:
        line = f"{datetime.now().astimezone():%H:%M:%S}  {safe_message(message)}"
        self._logs = [*self._logs[-199:], line]
        # Only sanitized, bounded application events; never SDK debug output.
        (self.root / "desktop.log").write_text("\n".join(self._logs) + "\n", encoding="utf-8")

    def _environment(self) -> dict[str, str]:
        return {**os.environ, "CARLEARN_STUDIO_HOME": str(self.root), "PYTHONIOENCODING": "utf-8"}

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda job: job["created"], reverse=True)
            if self._pairing:
                self._pairing.update(jobs, self.jobs_root)
            pairing: dict[str, Any] = self._pairing.snapshot() if self._pairing else {"active": False}
            pairing.update(phonePaired=bool(self._phone), phoneSeen=self._phone.get("lastSeen", ""))
            return {
                "jobs": [job.copy() for job in jobs],
                "logs": self._logs.copy(),
                "pairing": pairing,
                "libraryPath": str(self.jobs_root),
                "update": self.updater.snapshot(),
                "ui": {
                    "setting": self._language_setting,
                    "language": current_language(),
                    "system": i18n.system_language(),
                },
            }

    def set_ui_language(self, setting: str) -> dict[str, str]:
        """Persist the display language; the backend switches its own messages too."""
        with self._lock:
            write_setting(self.root, setting)
            self._language_setting = setting
            language = set_language(resolve(setting))
            self._log(tr("log.language", language=language))
            return {"setting": setting, "language": language}

    def install_update(self) -> None:
        with self._lock:
            if self.has_active_job():
                raise RuntimeError(tr("update.active"))
            if self.request_exit is None:
                raise RuntimeError(tr("update.unsupported"))
            self._closing = True
            try:
                self.updater.launch()
            except Exception:
                self._closing = False
                raise
            self.request_exit()

    def start(
        self,
        url: str,
        language: str,
        *,
        title: str | None = None,
        exam_code: str | None = None,
        instructions: str | None = None,
        chapter_parallelism: int = 2,
        voice: str | None = None,
        resume_id: str | None = None,
    ) -> dict[str, Any]:
        url, language = validate_request(url, language)
        selected_voice = validate_voice(voice, language)
        title, exam_code = validate_title(title), validate_exam_code(exam_code)
        instructions = validate_instructions(instructions)
        chapter_parallelism = validate_chapter_parallelism(chapter_parallelism)
        with self._lock:
            if self._closing:
                raise RuntimeError("App is closing")
            if any(existing["status"] in ACTIVE for existing in self._jobs.values()):
                raise ValueError(tr("job.alreadyRunning"))
            if resume_id:
                job = self._jobs[resume_id]
                if job["status"] in ACTIVE | {"completed"}:
                    raise ValueError(tr("job.notResumable"))
            else:
                job = {
                    "id": uuid.uuid4().hex,
                    "url": url,
                    "language": language,
                    "created": datetime.now(UTC).isoformat(),
                    "title": tr("job.newTitle"),
                    "chapterCount": 0,
                    "durationMs": 0,
                    "sha256": "",
                }
                self._jobs[job["id"]] = job
            if not resume_id:
                job["titleOverride"], job["examCodeOverride"] = title, exam_code
                job["instructions"] = instructions
                job["chapterParallelism"] = chapter_parallelism
                job["voice"] = selected_voice
                if title:
                    job["title"] = title
                if exam_code is not None:
                    job["examCode"] = exam_code
            request: dict[str, str | int] = {
                "url": url,
                "language": language,
                "uiLanguage": current_language(),
                "chapterParallelism": job.get("chapterParallelism", 2),
            }
            if job.get("titleOverride"):
                request["title"] = job["titleOverride"]
            if job.get("examCodeOverride") is not None:
                request["examCode"] = job["examCodeOverride"]
            if job.get("instructions"):
                request["instructions"] = job["instructions"]
            # Jobs created before voice selection have no entry and keep the Studio default voice.
            if job.get("voice"):
                request["voice"] = job["voice"]
            directory = self.jobs_root / job["id"]
            directory.mkdir(exist_ok=True)
            (directory / "cancel.request").unlink(missing_ok=True)
            (directory / "request.json").write_text(json.dumps(request), encoding="utf-8")
            now = datetime.now(UTC).isoformat()
            job.update(
                status="running",
                progress=0,
                stage="start",
                completed=0,
                total=0,
                message=tr("job.starting"),
                currentTitle="",
                progressParams={},
                startedAt=now,
                updatedAt=now,
                resumed=bool(resume_id),
            )
            self._save(job)
            try:
                self._process = subprocess.Popen(  # noqa: S603
                    worker_command("--worker", str(directory)),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    env=self._environment(),
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                )
            except OSError as error:
                job.update(status="failed", message=safe_message(str(error)))
                self._save(job)
                raise
            self._reader = threading.Thread(target=self._read, args=(job["id"], self._process), daemon=True)
            self._reader.start()
            self._log(tr("log.started", id=job["id"]))
            return job.copy()

    def resume(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs[job_id]
            return self.start(job["url"], job["language"], resume_id=job_id)

    def _read(self, job_id: str, process: subprocess.Popen[str]) -> None:
        failure: str | None = None
        result: dict[str, Any] | None = None
        if process.stdout is None:
            raise RuntimeError("Worker output pipe missing")
        try:
            for line in process.stdout:
                event = json.loads(line)
                with self._lock:
                    job = self._jobs[job_id]
                    match event["kind"]:
                        case "progress":
                            for key in ("progress", "stage", "completed", "total", "message"):
                                job[key] = event[key]
                            params = event.get("params") or {}
                            counters = {
                                key: value
                                for key, value in job.get("progressParams", {}).items()
                                if key in ("draftsCompleted", "mediaCompleted")
                            }
                            for key in (
                                "phaseCompleted",
                                "phaseTotal",
                                "chapter",
                                "elapsedMs",
                                "etaSeconds",
                                "draftsCompleted",
                                "mediaCompleted",
                            ):
                                value = params.get(key)
                                minimum = -1 if key == "etaSeconds" else 0
                                if type(value) is int and value >= minimum:
                                    counters[key] = value
                            if params.get("phase") in (
                                "crawl",
                                "draft",
                                "synthesis",
                                "encode",
                                "visuals",
                                "packaging",
                                "chapter",
                            ):
                                counters["phase"] = params["phase"]
                            job["progressParams"] = counters
                            if isinstance(params.get("course"), str):
                                job["courseTitle"] = display_title(params["course"])
                            code = params.get("examCode")
                            if isinstance(code, str) and (not code or EXAM_CODE.fullmatch(code)):
                                job["examCode"] = code
                            title = params.get("title")
                            job["currentTitle"] = (
                                display_title(title) if isinstance(title, str) and event["stage"] != "completed" else ""
                            )
                            job["updatedAt"] = datetime.now(UTC).isoformat()
                            self._log(f"{event['stage']}: {event['message']}")
                        case "result":
                            result = {key: value for key, value in event.items() if key != "kind"}
                        case "error":
                            failure = event["message"]
                        case _:
                            raise ValueError("Unknown worker event")
                    try:
                        self._save(job)
                    except OSError as error:
                        # Persisted progress is best effort; the worker keeps running.
                        self._log(tr("log.saveFailed", error=error))
        except (ValueError, TypeError, KeyError, OSError) as error:
            failure = safe_message(tr("worker.protocol", error=error))
            terminate_worker(process)
        finally:
            process.stdout.close()
            code = process.wait()
            if process.stdin:
                process.stdin.close()
            with self._lock:
                # A confirmed delete may already have removed the job.
                job = self._jobs.get(job_id) or {}
                if job:
                    if job["status"] == "cancelling":
                        job.update(status="cancelled", message=tr("job.cancelled"))
                    elif code == 0 and result is not None and (self.jobs_root / job_id / "course.clpkg").is_file():
                        original_url = str(result.pop("originalUrl", "") or "")
                        notes = str(result.pop("authoringNotes", "") or "")
                        voice = str(result.pop("voice", "") or "")
                        job.update(result)
                        if original_url and not job.get("url"):
                            job["url"] = original_url
                        if notes and not job.get("instructions"):
                            job["instructions"] = notes
                        if voice in VOICES:
                            job["voice"] = voice
                        job.update(status="completed", progress=100, stage="completed", message=tr("job.ready"))
                    else:
                        job.update(status="failed", message=failure or tr("job.workerExit", code=code))
                    self._log(job["message"])
                    self._save(job)

    def cancel(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if job["status"] not in ACTIVE or self._process is None:
                raise ValueError(tr("job.notRunning"))
            if job["status"] == "cancelling":
                return
            job.update(status="cancelling", message=tr("job.cancelRequested"))
            self._save(job)
            (self.jobs_root / job_id / "cancel.request").touch()

    def discard(self, job_id: str) -> dict[str, str]:
        """Forget an unfinished job; content-addressed drafts and audio stay reusable."""
        with self._lock:
            job = self._jobs[job_id]
            if job["status"] in ACTIVE | {"completed"}:
                raise ValueError(tr("job.discardOnly"))
            shutil.rmtree(self.jobs_root / job_id, ignore_errors=True)
            del self._jobs[job_id]
            self._log(tr("log.discarded", id=job_id))
            return {"url": job["url"], "language": job["language"], "voice": job.get("voice", "")}

    def delete(self, job_id: str, stop_running: bool = False) -> None:
        """Remove a course or job with its working data. Nothing on the phone is touched.

        A running production is only stopped when the caller explicitly confirmed it.
        """
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise ValueError(tr("course.notFound"))
            running = job["status"] in ACTIVE
            if running and not stop_running:
                raise ValueError(tr("delete.running"))
            process, reader = (self._process, self._reader) if running else (None, None)
            if running:
                self._log(tr("log.deleteStopping", title=job["title"]))
        if process is not None and process.poll() is None:
            terminate_worker(process)
        if reader is not None:
            reader.join(timeout=15)
        with self._lock:
            self._jobs.pop(job_id, None)
            directory = self.jobs_root / job_id
            shutil.rmtree(directory, ignore_errors=True)
            if directory.exists():
                raise ValueError(tr("delete.inUse"))
            if self._pairing:
                self._pairing.update(list(self._jobs.values()), self.jobs_root)
            self._log(tr("log.deleted", title=job["title"]))

    def start_pairing(self, host: str = "") -> None:
        with self._lock:
            if self._pairing:
                raise ValueError(tr("pair.running"))
            host = host.strip()
            if not host:
                hosts = [item["address"] for item in candidate_hosts()]
                if not hosts:
                    raise ValueError(tr("pair.noHost"))
                # A paired phone remembers the address from its QR code; keep it while it is still ours.
                remembered = self._phone.get("host")
                host = remembered if isinstance(remembered, str) and remembered in hosts else hosts[0]
            self._pairing = PairingServer(self.root, host, on_event=self._pairing_event)
            self._pairing.update(list(self._jobs.values()), self.jobs_root)
            self._log(tr("log.pairStarted", address=self._pairing.address))

    def _pairing_event(self, kind: str, job_id: str = "", sent: int = 0, size: int = 0) -> None:
        """Called from HTTPS handler threads without holding server locks."""
        with self._lock:
            now = datetime.now(UTC).isoformat()
            if kind == "paired" and self._pairing:
                self._phone = {"host": self._pairing.host, "pairedAt": now, "lastSeen": now}
                self._store_phone()
                self._log(tr("log.phonePaired"))
                return
            if kind == "seen":
                if self._phone:
                    self._phone["lastSeen"] = now
                return
            job = self._jobs.get(job_id)
            if job is None or job["status"] != "completed":
                return
            delivery = job.get("delivery") or {}
            if kind == "transfer":
                if delivery.get("state") == "received":
                    return
                done = size > 0 and sent >= size
                delivery = {
                    **delivery,
                    "state": "sent" if done else "transferring",
                    "progress": 100 if done else min(99, sent * 100 // max(size, 1)),
                }
            elif kind == "transfer-failed":
                delivery = {**delivery, "state": "waiting", "progress": 0}
            elif kind == "received":
                delivery = {**delivery, "state": "received", "progress": 100, "receivedAt": now}
                self._log(tr("log.received", title=job["title"]))
            else:
                return
            job["delivery"] = delivery
            with suppress(OSError):
                self._save(job)
            if self._pairing and kind in {"received", "transfer-failed"}:
                self._pairing.update(list(self._jobs.values()), self.jobs_root)

    def send_to_phone(self, job_id: str) -> dict[str, Any]:
        """Offer a finished course in the outbox; start sharing if needed. The phone pulls it while open."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job["status"] != "completed" or not (self.jobs_root / job_id / "course.clpkg").is_file():
                raise ValueError(tr("send.onlyFinished"))
            job["delivery"] = {"state": "waiting", "progress": 0, "requestedAt": datetime.now(UTC).isoformat()}
            self._save(job)
            if not self._pairing:
                self.start_pairing()
            elif self._pairing:
                self._pairing.update(list(self._jobs.values()), self.jobs_root)
            self._log(tr("log.send", title=job["title"]))
            return {"phonePaired": bool(self._phone)}

    def forget_phone(self) -> None:
        """Revoke the phone's lasting access; a new QR scan is required afterwards."""
        with self._lock:
            self.stop_pairing()
            (self.root / "phone.json").unlink(missing_ok=True)
            (self.root / "access.token").unlink(missing_ok=True)
            self._phone = {}
            self._log(tr("log.unpaired"))

    def _identity_task(self, task: str, payload: dict[str, Any], job: Path | None = None) -> dict[str, Any]:
        args = ["--identity", task] + (["--job", str(job)] if job else [])
        result = subprocess.run(  # noqa: S603
            worker_command(*args),
            input=json.dumps(payload) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
            env=self._environment(),
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        events = [json.loads(line) for line in result.stdout.splitlines() if line.strip().startswith("{")]
        if result.returncode or not events or events[-1]["kind"] == "error":
            raise RuntimeError(events[-1].get("message", tr("task.failed")) if events else tr("worker.failed"))
        return dict(events[-1])

    def detect_course(self, url: str, language: str) -> dict[str, str]:
        url, language = validate_request(url, language)
        event = self._identity_task("detect", {"url": url, "language": language})
        code = event.get("examCode") or ""
        return {
            "examCode": code if isinstance(code, str) and EXAM_CODE.fullmatch(code) else "",
            "officialTitle": display_title(str(event.get("officialTitle") or "")),
        }

    def rename_course(
        self, job_id: str, title: str | None, exam_code: str | None, source_url: str | None = None
    ) -> dict[str, Any]:
        """Rewrite manifest and cover of a finished package in place; nothing is produced again."""
        title, exam_code = validate_title(title), validate_exam_code(exam_code)
        source_url = validate_source_url(source_url) if source_url else None
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job["status"] != "completed":
                raise ValueError(tr("rename.onlyFinished"))
            if (job.get("delivery") or {}).get("state") == "transferring":
                raise ValueError(tr("rename.transferring"))
        payload: dict[str, Any] = {"title": title, "examCode": exam_code}
        if source_url:
            payload["sourceUrl"] = source_url
        event = self._identity_task("retitle", payload, self.jobs_root / job_id)
        with self._lock:
            job = self._jobs[job_id]
            if source_url:
                job["url"] = source_url
            new_title = display_title(str(event["title"]))
            job.update(
                title=new_title,
                # The UI prefers the progress title; keep it in sync so the new name shows everywhere.
                courseTitle=new_title,
                examCode=str(event.get("examCode") or ""),
                sha256=str(event["sha256"]),
            )
            if event.get("officialTitle"):
                job["officialTitle"] = display_title(str(event["officialTitle"]))
            if (job.get("delivery") or {}).get("state") == "received":
                # The phone holds the old file; it replaces it (keeping progress) after a new send.
                job["delivery"] = {**job["delivery"], "state": "outdated"}
            self._save(job)
            self._log(tr("log.renamed", title=job["title"]))
            return job.copy()

    def open_source(self, job_id: str, opener: Callable[[str], object] = webbrowser.open) -> str:
        """Open a course's original page in the default browser; only stored, validated URLs."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or not job.get("url"):
                raise ValueError(tr("source.missing"))
            url = validate_source_url(str(job["url"]))
        opener(url)
        return url

    def _verified_package(self, job_id: str) -> VerifiedPackage:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job["status"] != "completed":
                raise ValueError(tr("play.onlyFinished"))
        path = self.jobs_root / job_id / "course.clpkg"
        if not path.is_file():
            raise ValueError(tr("package.missing"))
        return VerifiedPackage(path, signing_key(self.root).public_key())

    def preview_course(self, job_id: str) -> dict[str, Any]:
        """Verified outline of a finished package for the local preview player."""
        with self._verified_package(job_id) as package:
            return {"jobId": job_id, **outline(package)}

    def preview_chapter(self, job_id: str, chapter_id: str) -> dict[str, Any]:
        with self._verified_package(job_id) as package:
            return chapter_media(package, chapter_id)

    def stop_pairing(self) -> None:
        with self._lock:
            if self._pairing:
                self._pairing.close()
                self._pairing = None
                self._log(tr("log.pairStopped"))

    def close(self) -> None:
        with self._lock:
            self._closing = True
            for job in self._jobs.values():
                if job["status"] in ACTIVE:
                    self.cancel(job["id"])
            process, reader = self._process, self._reader
        if process and process.poll() is None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                terminate_worker(process)
                process.wait(timeout=10)
        if reader:
            reader.join(timeout=12)
        self.stop_pairing()


class Bridge:
    def __init__(self, controller: Controller) -> None:
        self._controller = controller

    def get_snapshot(self) -> dict[str, Any]:
        return self._controller.snapshot()

    def check_update(self) -> None:
        self._controller.updater.begin()

    def download_update(self) -> None:
        self._controller.updater.begin(download=True)

    def install_update(self) -> None:
        self._controller.install_update()

    def start_build(
        self,
        url: str,
        language: str,
        title: str | None = None,
        exam_code: str | None = None,
        instructions: str | None = None,
        chapter_parallelism: int = 2,
        voice: str | None = None,
    ) -> dict[str, Any]:
        return self._controller.start(
            url,
            language,
            title=title,
            exam_code=exam_code,
            instructions=instructions,
            chapter_parallelism=chapter_parallelism,
            voice=voice,
        )

    def detect_course(self, url: str, language: str) -> dict[str, str]:
        return self._controller.detect_course(url, language)

    def rename_course(
        self, job_id: str, title: str | None, exam_code: str | None, source_url: str | None = None
    ) -> dict[str, Any]:
        return self._controller.rename_course(job_id, title, exam_code, source_url)

    def open_source(self, job_id: str) -> str:
        return self._controller.open_source(job_id)

    def preview_course(self, job_id: str) -> dict[str, Any]:
        return self._controller.preview_course(job_id)

    def preview_chapter(self, job_id: str, chapter_id: str) -> dict[str, Any]:
        return self._controller.preview_chapter(job_id, chapter_id)

    def send_to_phone(self, job_id: str) -> dict[str, Any]:
        return self._controller.send_to_phone(job_id)

    def forget_phone(self) -> None:
        self._controller.forget_phone()

    def set_ui_language(self, setting: str) -> dict[str, str]:
        return self._controller.set_ui_language(setting)

    def cancel_build(self, job_id: str) -> None:
        self._controller.cancel(job_id)

    def resume_build(self, job_id: str) -> dict[str, Any]:
        return self._controller.resume(job_id)

    def delete_course(self, job_id: str, stop_running: bool = False) -> None:
        self._controller.delete(job_id, bool(stop_running))

    def discard_build(self, job_id: str) -> dict[str, str]:
        return self._controller.discard(job_id)

    def save_token(self, token: str) -> None:
        credentials.save_token(token)

    def delete_token(self) -> None:
        credentials.delete_token()

    def auth_status(self) -> dict[str, Any]:
        result = subprocess.run(  # noqa: S603
            worker_command("--auth"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            env=self._controller._environment(),
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        if result.returncode or not events or events[-1]["kind"] != "auth":
            message = events[-1].get("message", tr("auth.failed")) if events else tr("worker.failed")
            raise RuntimeError(message)
        return dict(events[-1])

    def login(self) -> None:
        executable = shutil.which("copilot")
        if executable is None:
            raise RuntimeError(tr("copilot.missing"))
        subprocess.Popen(  # noqa: S603
            [executable, "login"],
            creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0,
        )

    def network_hosts(self) -> list[dict[str, Any]]:
        return candidate_hosts()

    def start_pairing(self, host: str = "") -> None:
        self._controller.start_pairing(host)

    def stop_pairing(self) -> None:
        self._controller.stop_pairing()

    def open_library(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError(tr("explorer.windowsOnly"))
        os.startfile(self._controller.jobs_root)  # noqa: S606
