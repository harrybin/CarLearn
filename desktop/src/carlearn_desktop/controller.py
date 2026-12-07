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
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil
from carlearn_studio.allowlist import is_allowed_url

from carlearn_desktop import credentials
from carlearn_desktop.network import candidate_hosts
from carlearn_desktop.pairing import PairingServer
from carlearn_desktop.worker import safe_message

ACTIVE = {"running", "cancelling"}


def display_title(value: str) -> str:
    """Titles come from crawled web content; keep them single-line and short for the UI."""
    return " ".join(safe_message(value).split())[:200]


def desktop_home() -> Path:
    configured = os.environ.get("CARLEARN_DESKTOP_HOME")
    if configured:
        return Path(configured)
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CarLearnStudio"


def worker_command(*args: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    return [sys.executable, "-m", "carlearn_desktop", *args]


def validate_request(url: str, language: str) -> tuple[str, str]:
    url = url.strip()
    if len(url) > 2048 or not is_allowed_url(url):
        raise ValueError("Only https://learn.microsoft.com course or unit URLs are supported")
    if language not in {"de", "en"}:
        raise ValueError("Choose German or English")
    return url, language


def terminate_worker(process: subprocess.Popen[str]) -> None:
    """Include the Windows venv launcher child and any dedicated SDK child."""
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
        self._jobs: dict[str, dict[str, Any]] = {}
        self._logs: list[str] = []
        for path in sorted(self.jobs_root.glob("*/status.json")):
            job = json.loads(path.read_text(encoding="utf-8"))
            if job["id"] != path.parent.name or not re.fullmatch(r"[a-f0-9]{32}", job["id"]):
                raise ValueError("Invalid job identity in desktop state")
            if job["status"] in ACTIVE:
                job.update(
                    status="interrupted",
                    message="Produktion unterbrochen (App beendet). Fertige Kapitel werden beim Fortsetzen übernommen.",
                )
                self._save(job)
            if job["status"] == "completed" and not (path.parent / "course.clpkg").is_file():
                job.update(status="failed", message="Paketdatei fehlt. Bitte erneut erzeugen.")
                self._save(job)
            self._jobs[job["id"]] = job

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
            return {
                "jobs": [job.copy() for job in jobs],
                "logs": self._logs.copy(),
                "pairing": self._pairing.snapshot() if self._pairing else {"active": False},
                "libraryPath": str(self.jobs_root),
            }

    def start(self, url: str, language: str, *, resume_id: str | None = None) -> dict[str, Any]:
        url, language = validate_request(url, language)
        with self._lock:
            if self._closing:
                raise RuntimeError("App is closing")
            if any(existing["status"] in ACTIVE for existing in self._jobs.values()):
                raise ValueError("Ein Kurs wird bereits erzeugt. Bitte zuerst abbrechen.")
            if resume_id:
                job = self._jobs[resume_id]
                if job["status"] in ACTIVE | {"completed"}:
                    raise ValueError("Dieser Auftrag kann nicht fortgesetzt werden")
            else:
                job = {
                    "id": uuid.uuid4().hex,
                    "url": url,
                    "language": language,
                    "created": datetime.now(UTC).isoformat(),
                    "title": "Neuer Lernkurs",
                    "chapterCount": 0,
                    "durationMs": 0,
                    "sha256": "",
                }
                self._jobs[job["id"]] = job
            directory = self.jobs_root / job["id"]
            directory.mkdir(exist_ok=True)
            (directory / "cancel.request").unlink(missing_ok=True)
            (directory / "request.json").write_text(json.dumps({"url": url, "language": language}), encoding="utf-8")
            now = datetime.now(UTC).isoformat()
            job.update(
                status="running",
                progress=0,
                stage="start",
                completed=0,
                total=0,
                message="Studio startet …",
                currentTitle="",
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
            self._log("Auftrag gestartet: " + job["id"])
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
                            if isinstance(params.get("course"), str):
                                job["courseTitle"] = display_title(params["course"])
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
                        self._log(f"Status konnte nicht gespeichert werden: {error}")
        except (ValueError, TypeError, KeyError, OSError) as error:
            failure = safe_message(f"Worker-Protokollfehler: {error}")
            terminate_worker(process)
        finally:
            process.stdout.close()
            code = process.wait()
            if process.stdin:
                process.stdin.close()
            with self._lock:
                job = self._jobs[job_id]
                if job["status"] == "cancelling":
                    job.update(status="cancelled", message="Abgebrochen. Entwürfe bleiben zum Fortsetzen erhalten.")
                elif code == 0 and result is not None and (self.jobs_root / job_id / "course.clpkg").is_file():
                    job.update(result)
                    job.update(status="completed", progress=100, stage="completed", message="Paket bereit")
                else:
                    job.update(status="failed", message=failure or f"Worker beendet (Exit {code}); bitte fortsetzen.")
                self._log(job["message"])
                self._save(job)

    def cancel(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if job["status"] not in ACTIVE or self._process is None:
                raise ValueError("Auftrag läuft nicht")
            if job["status"] == "cancelling":
                return
            job.update(status="cancelling", message="Abbruch angefordert; laufender Schritt wird beendet …")
            self._save(job)
            (self.jobs_root / job_id / "cancel.request").touch()

    def discard(self, job_id: str) -> dict[str, str]:
        """Forget an unfinished job; content-addressed drafts and audio stay reusable."""
        with self._lock:
            job = self._jobs[job_id]
            if job["status"] in ACTIVE | {"completed"}:
                raise ValueError("Nur unterbrochene oder fehlgeschlagene Aufträge können verworfen werden")
            shutil.rmtree(self.jobs_root / job_id, ignore_errors=True)
            del self._jobs[job_id]
            self._log("Auftrag verworfen: " + job_id)
            return {"url": job["url"], "language": job["language"]}

    def start_pairing(self, host: str = "") -> None:
        with self._lock:
            if self._pairing:
                raise ValueError("Kopplung läuft bereits. Für neuen QR-Code zuerst stoppen.")
            host = host.strip()
            if not host:
                hosts = candidate_hosts()
                if not hosts:
                    raise ValueError(
                        "Keine private WLAN- oder LAN-Adresse gefunden. PC mit dem Heimnetz verbinden "
                        "oder unter „Erweitert“ eine Adresse eingeben."
                    )
                host = hosts[0]["address"]
            self._pairing = PairingServer(self.root, host)
            self._pairing.update(list(self._jobs.values()), self.jobs_root)
            self._log(f"HTTPS-Freigabe gestartet ({self._pairing.address}).")

    def stop_pairing(self) -> None:
        with self._lock:
            if self._pairing:
                self._pairing.close()
                self._pairing = None
                self._log("HTTPS-Freigabe gestoppt.")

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

    def start_build(self, url: str, language: str) -> dict[str, Any]:
        return self._controller.start(url, language)

    def cancel_build(self, job_id: str) -> None:
        self._controller.cancel(job_id)

    def resume_build(self, job_id: str) -> dict[str, Any]:
        return self._controller.resume(job_id)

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
            message = (
                events[-1].get("message", "Copilot-Anmeldung fehlgeschlagen") if events else "Worker fehlgeschlagen"
            )
            raise RuntimeError(message)
        return dict(events[-1])

    def login(self) -> None:
        executable = shutil.which("copilot")
        if executable is None:
            raise RuntimeError("Copilot CLI fehlt. Bitte CLI installieren oder einen Token hinterlegen.")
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
            raise RuntimeError("Explorer is available only on Windows")
        os.startfile(self._controller.jobs_root)  # noqa: S606
