"""Authenticated, certificate-pinned local HTTPS pairing and build jobs."""

import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import re
import secrets
import socket
import ssl
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import NotRequired, TextIO, TypedDict
from urllib.parse import urlencode

import httpx
import qrcode
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from learnontheroad_studio.allowlist import is_allowed_url
from learnontheroad_studio.crawler import LearnCrawler
from learnontheroad_studio.language import default_course_language, validate_language
from learnontheroad_studio.models import normalize_instructions
from learnontheroad_studio.packaging import protect_private_file, validate_identity
from learnontheroad_studio.pipeline import ProgressEvent, build_package
from learnontheroad_studio.state import signing_key, state_directory, write_secret

LOG = logging.getLogger(__name__)


class Job(TypedDict):
    id: str
    status: str
    progress: float
    message: str
    packageReady: bool
    stage: NotRequired[str]
    messageKey: NotRequired[str]
    title: NotRequired[str]
    examCode: NotRequired[str]
    originalUrl: NotRequired[str]


def tls_identity(root: Path, host: str) -> tuple[Path, Path, str]:
    cert_path, key_path = root / "tls.pem", root / "tls.key"
    regenerate = not cert_path.exists() or not key_path.exists()
    if not regenerate:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        regenerate = cert.not_valid_after_utc < datetime.now(UTC) + timedelta(days=1)
    if regenerate:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "LearnOnTheRoad Studio")])
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.now(UTC) - timedelta(minutes=5))
            .not_valid_after(datetime.now(UTC) + timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(host))]), critical=False)
            .sign(key, hashes.SHA256())
        )
        write_secret(
            key_path,
            key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            ),
        )
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    fingerprint = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
    return cert_path, key_path, fingerprint


class StudioService:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.pair_token = secrets.token_urlsafe(32)
        token_path = root / "access.token"
        self.access_token = token_path.read_text() if token_path.exists() else secrets.token_urlsafe(32)
        if not token_path.exists():
            write_secret(token_path, self.access_token.encode())
        self.paired = False
        self.jobs: dict[str, Job] = {}
        self.packages: dict[str, Path] = {}
        self.submissions: dict[str, tuple[str, str]] = {}
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="learnontheroad-build")
        self.cancel = threading.Event()
        jobs_dir = root / "jobs"
        jobs_dir.mkdir(exist_ok=True)
        for path in jobs_dir.glob("*/status.json"):
            job: Job = json.loads(path.read_text())
            if job["status"] in {"queued", "running"}:
                job.update({"status": "failed", "message": "Studio restarted; please submit the job again"})
            self.jobs[job["id"]] = job
            request_path = path.parent / "request.json"
            if request_path.exists():
                request = json.loads(request_path.read_text())
                if request["idempotencyKey"] is not None:
                    self.submissions[request["idempotencyKey"]] = (request["digest"], job["id"])
            package = path.parent / "course.clpkg"
            if job["status"] == "completed" and package.exists():
                self.packages[job["id"]] = package
            else:
                job["packageReady"] = False

    def authorized(self, header: str | None, *, pairing: bool = False) -> bool:
        expected = self.pair_token if pairing else self.access_token
        return header is not None and secrets.compare_digest(header, "Bearer " + expected)

    def pair(self) -> dict[str, str]:
        with self.lock:
            if self.paired:
                raise ValueError("Pairing token already used; restart Studio for a new QR code")
            self.paired = True
        key = signing_key(self.root)
        public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return {"publicKey": base64.b64encode(public).decode(), "token": self.access_token}

    def submit(
        self,
        url: str,
        language: str,
        model: str = "auto",
        idempotency_key: str | None = None,
        *,
        title: str | None = None,
        exam_code: str | None = None,
        instructions: str | None = None,
    ) -> Job:
        if not is_allowed_url(url):
            raise ValueError("Only https://learn.microsoft.com URLs are supported")
        language = validate_language(language)
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", model):
            raise ValueError("Invalid Copilot model ID")
        if idempotency_key is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", idempotency_key):
            raise ValueError("Invalid idempotency key")
        if title is not None:
            title = title.strip() or None
            if title is not None:
                validate_identity(title, None)
        if exam_code is not None:
            exam_code = exam_code.strip().upper()
            if exam_code:
                validate_identity("x", exam_code)
        overrides = [title, exam_code] if title is not None or exam_code is not None else []
        notes = normalize_instructions(instructions)
        guidance = ["instructions", notes] if notes else []
        digest = hashlib.sha256(json.dumps([url, language, model, *overrides, *guidance]).encode()).hexdigest()
        with self.lock:
            if idempotency_key is not None and idempotency_key in self.submissions:
                previous_digest, job_id = self.submissions[idempotency_key]
                if previous_digest != digest:
                    raise ValueError("Idempotency key was already used for another request")
                return self.jobs[job_id].copy()
            if sum(job["status"] in {"queued", "running"} for job in self.jobs.values()) >= 3:
                raise ValueError("Studio queue is full")
            job: Job = {
                "id": uuid.uuid4().hex,
                "status": "queued",
                "progress": 0.0,
                "message": "",
                "packageReady": False,
            }
            self.jobs[job["id"]] = job
            directory = self.root / "jobs" / job["id"]
            directory.mkdir()
            (directory / "request.json").write_text(
                json.dumps(
                    {
                        "idempotencyKey": idempotency_key,
                        "digest": digest,
                        "url": url,
                        "language": language,
                        "model": model,
                        "title": title,
                        "examCode": exam_code,
                        "instructions": notes,
                    }
                )
            )
            if idempotency_key is not None:
                self.submissions[idempotency_key] = (digest, job["id"])
            self._save(job)
        self.pool.submit(self._build, job["id"], url, language, directory, model, title, exam_code, notes)
        return job.copy()

    def preview(self, url: str, language: str) -> dict[str, object]:
        if not is_allowed_url(url):
            raise ValueError("Only https://learn.microsoft.com URLs are supported")
        language = validate_language(language)
        with httpx.Client(timeout=60) as http:
            source = LearnCrawler(http, language=language).crawl(url)
        words = sum(len(unit.text.split()) for unit in source.units)
        return {
            "title": source.official_title or source.title,
            "officialTitle": source.official_title,
            "examCode": source.exam_code or "",
            "language": language,
            "chapterCount": len(source.units),
            "estimatedDurationMinutes": max(1, words // 140),
            "units": [{"title": unit.title, "url": unit.url} for unit in source.units],
            "skills": source.skills,
        }

    def _save(self, job: Job) -> None:
        path = self.root / "jobs" / job["id"] / "status.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(job), encoding="utf-8")
        temporary.replace(path)

    def _build(
        self,
        job_id: str,
        url: str,
        language: str,
        directory: Path,
        model: str = "auto",
        title: str | None = None,
        exam_code: str | None = None,
        instructions: str = "",
    ) -> None:
        def progress(event: ProgressEvent) -> None:
            with self.lock:
                job = self.jobs[job_id]
                job.update(
                    {
                        "status": "running",
                        "progress": event.progress / 100,
                        "message": event.message,
                        "stage": event.stage,
                        "messageKey": event.message_key,
                    }
                )
                self._save(job)

        try:
            result = build_package(
                url,
                language,
                directory,
                progress=progress,
                cancel=self.cancel,
                model=model,
                title=title,
                exam_code=exam_code,
                instructions=instructions,
            )
            with self.lock:
                self.packages[job_id] = result.package_path
                self.jobs[job_id].update(
                    {
                        "status": "completed",
                        "progress": 1.0,
                        "packageReady": True,
                        "message": result.title,
                        "title": result.title,
                        "examCode": result.exam_code or "",
                        "originalUrl": result.original_url,
                    }
                )
                self._save(self.jobs[job_id])
        except Exception as error:
            LOG.exception("Studio job failed: %s", job_id)
            with self.lock:
                self.jobs[job_id].update({"status": "failed", "message": str(error), "packageReady": False})
                self._save(self.jobs[job_id])

    def close(self) -> None:
        self.cancel.set()
        self.pool.shutdown(wait=True, cancel_futures=True)


async def list_models() -> list[dict[str, str]]:
    # Imported lazily: the SDK takes seconds to import and the desktop UI process only needs it here.
    from copilot import CopilotClient

    async with CopilotClient() as client:
        status = await client.get_auth_status()
        if not status.isAuthenticated:
            raise RuntimeError(f"Copilot authentication failed: {status.statusMessage}")
        return [{"id": model.id, "name": model.name} for model in await client.list_models()]


def handler_for(service: StudioService) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            LOG.info("Studio HTTP: %s", format % args)

        def _json(self, status: int, body: object) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if not service.authorized(self.headers.get("Authorization"), pairing=self.path == "/pair"):
                self._json(401, {"error": "Unauthorized"})
                return
            try:
                if self.path == "/pair":
                    self._json(200, service.pair())
                elif self.path == "/models":
                    self._json(200, {"models": asyncio.run(list_models())})
                elif self.path.startswith("/jobs/"):
                    parts = self.path.strip("/").split("/")
                    with service.lock:
                        job = service.jobs.get(parts[1])
                        package = service.packages.get(parts[1])
                        snapshot = job.copy() if job else None
                    if snapshot is None:
                        self._json(404, {"error": "Job not found"})
                    elif len(parts) == 3 and parts[2] == "package" and package is not None:
                        self.send_response(200)
                        self.send_header("Content-Type", "application/octet-stream")
                        self.send_header("Content-Length", str(package.stat().st_size))
                        self.end_headers()
                        with package.open("rb") as stream:
                            while chunk := stream.read(65536):
                                self.wfile.write(chunk)
                    elif len(parts) == 2:
                        self._json(200, snapshot)
                    else:
                        self._json(404, {"error": "Package not ready"})
                else:
                    self._json(404, {"error": "Not found"})
            except (ValueError, RuntimeError) as error:
                self._json(400, {"error": str(error)})

        def do_POST(self) -> None:
            if not service.authorized(self.headers.get("Authorization")):
                self._json(401, {"error": "Unauthorized"})
                return
            if self.path not in {"/jobs", "/preview"}:
                self._json(404, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    raise ValueError("Invalid request size")
                body = json.loads(self.rfile.read(length))
                url = body.get("url")
                language = body.get("language") or (default_course_language(url) if isinstance(url, str) else None)
                if not isinstance(url, str) or not isinstance(language, str):
                    raise ValueError("URL and an explicit or detectable language are required")
                if self.path == "/preview":
                    self._json(200, service.preview(url, language))
                else:
                    model = body.get("model") or "auto"
                    if not isinstance(model, str):
                        raise ValueError("Model must be a Copilot model ID")
                    title = body.get("title")
                    exam_code = body.get("examCode")
                    instructions = body.get("instructions")
                    if not isinstance(title, str | None) or not isinstance(exam_code, str | None):
                        raise ValueError("title and examCode must be strings")
                    if not isinstance(instructions, str | None):
                        raise ValueError("instructions must be a string")
                    self._json(
                        202,
                        service.submit(
                            url,
                            language,
                            model,
                            self.headers.get("Idempotency-Key"),
                            title=title,
                            exam_code=exam_code,
                            instructions=instructions,
                        ),
                    )
            except (ValueError, TypeError, AttributeError) as error:
                self._json(400, {"error": str(error)})
            except httpx.HTTPError as error:
                LOG.exception("Learn preview request failed")
                self._json(502, {"error": str(error)})

    return Handler


class ExclusiveHTTPServer(ThreadingHTTPServer):
    """Refuses a port that another Studio still holds; SO_REUSEADDR on Windows would let both accept connections."""

    allow_reuse_address = False

    def server_bind(self) -> None:
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        super().server_bind()


def print_qr(matrix: list[list[bool]], output: TextIO) -> None:
    for row in matrix:
        output.write("".join("##" if cell else "  " for cell in row) + "\n")
    output.flush()


def serve(host: str, port: int, *, root: Path | None = None) -> None:
    address = ipaddress.ip_address(host)
    if address.version != 4 or not (address.is_private or address.is_loopback) or address.is_unspecified:
        raise ValueError("Studio must bind a specific private or loopback IPv4 address")
    root = root or state_directory()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    cert, key, fingerprint = tls_identity(root, host)
    # Bind before announcing a QR code, so a busy port never shows a code that another process would answer.
    try:
        server = ExclusiveHTTPServer((host, port), handler_for(service := StudioService(root)))
    except OSError as error:
        raise RuntimeError(f"Port {port} is already in use; is another LearnOnTheRoad Studio running?") from error
    uri = "carlearn://pair?" + urlencode({"host": host, "port": port, "fp": fingerprint, "token": service.pair_token})
    write_secret(root / "pairing.uri", uri.encode())
    qr = qrcode.QRCode()
    qr.add_data(uri)
    qr.make(fit=True)
    import sys

    with (root / "pairing.png").open("wb") as image:
        protect_private_file(root / "pairing.png")
        qr.make_image().save(image)
    print_qr(qr.get_matrix(), sys.stdout)
    print(uri, flush=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    try:
        server.serve_forever()
    finally:
        service.close()
        server.server_close()
