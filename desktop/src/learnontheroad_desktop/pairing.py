"""Opt-in LAN sharing using Studio's pinned, authenticated HTTPS protocol."""

import base64
import io
import ipaddress
import re
import socket
import ssl
import sys
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import qrcode

from learnontheroad_desktop.i18n import tr


def validate_host(host: str) -> str:
    address = ipaddress.IPv4Address(host)
    if (
        not address.is_private
        or address.is_loopback
        or address.is_unspecified
        or address.is_link_local
        or address.is_multicast
    ):
        raise ValueError(tr("pair.host"))
    return str(address)


PACKAGE_PATH = re.compile(r"/jobs/([a-f0-9]{32})/package")
RECEIVED_PATH = re.compile(r"/outbox/([a-f0-9]{32})/received")
LISTING_KEYS = ("id", "title", "examCode", "language", "chapterCount", "durationMs", "sha256")


class ExclusiveHTTPServer(ThreadingHTTPServer):
    """Windows would otherwise let a second process bind the same port and steal requests at random."""

    allow_reuse_address = sys.platform != "win32"

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
        super().server_bind()


PairingEvent = Callable[..., None]


class PairingServer:
    def __init__(self, root: Path, host: str, port: int = 8765, *, on_event: PairingEvent | None = None) -> None:
        host = validate_host(host)
        self.host = host
        self._notify: PairingEvent = on_event or (lambda *args, **kwargs: None)
        if not 1024 <= port <= 65535:
            raise ValueError(tr("pair.port"))
        # Deferred so opening the desktop UI does not import the Studio server stack.
        from learnontheroad_studio.server import StudioService, handler_for, tls_identity
        from learnontheroad_studio.state import signing_key

        signing_key(root)
        cert, key, fingerprint = tls_identity(root, host)
        self._service = StudioService(root)
        self._library: list[dict[str, Any]] = []
        self._outbox: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        parent = handler_for(self._service)
        owner = self

        class Handler(parent):  # type: ignore[misc, valid-type]
            def log_message(self, format: str, *args: object) -> None:
                # Never log Authorization headers or pairing URIs.
                pass

            def _json(self, status: int, body: object) -> None:
                if self.path == "/pair" and status == 200:
                    owner._notify("paired")
                super()._json(status, body)

            def _authorized(self) -> bool:
                if owner._service.authorized(self.headers.get("Authorization")):
                    owner._notify("seen")
                    return True
                self._json(401, {"error": "Unauthorized"})
                return False

            def do_POST(self) -> None:
                # Sharing stays read-only; the only write is the phone confirming a successful import.
                match = RECEIVED_PATH.fullmatch(self.path)
                if match is None:
                    self._json(405, {"error": "Desktop sharing is read-only"})
                    return
                if not self._authorized():
                    return
                length = int(self.headers.get("Content-Length") or 0)
                if length > 1024:
                    self._json(400, {"error": "Invalid request size"})
                    return
                self.rfile.read(length)
                with owner._lock:
                    known = any(item["id"] == match.group(1) for item in owner._outbox)
                if not known:
                    self._json(404, {"error": "Not in outbox"})
                    return
                owner._notify("received", match.group(1))
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self) -> None:
                if self.path in {"/library", "/outbox"}:
                    if self._authorized():
                        with owner._lock:
                            listing = owner._library if self.path == "/library" else owner._outbox
                            self._json(200, {"packages": [item.copy() for item in listing]})
                    return
                match = PACKAGE_PATH.fullmatch(self.path)
                if match:
                    if self._authorized():
                        self._send_package(match.group(1))
                    return
                super().do_GET()

            def _send_package(self, job_id: str) -> None:
                with owner._service.lock:
                    path = owner._service.packages.get(job_id)
                if path is None or not path.is_file():
                    self._json(404, {"error": "Package not ready"})
                    return
                size = path.stat().st_size
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                sent = 0
                reported = -1
                try:
                    with path.open("rb") as stream:
                        while chunk := stream.read(65536):
                            self.wfile.write(chunk)
                            sent += len(chunk)
                            percent = sent * 100 // max(size, 1)
                            if percent != reported:
                                reported = percent
                                owner._notify("transfer", job_id, sent, size)
                except OSError:
                    owner._notify("transfer-failed", job_id)
                    raise

        handler: type[BaseHTTPRequestHandler] = Handler
        try:
            self._server = ExclusiveHTTPServer((host, port), handler)
            self._server.daemon_threads = True
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(cert, key)
            self._server.socket = context.wrap_socket(self._server.socket, server_side=True)
        except Exception:
            self._service.close()
            if hasattr(self, "_server"):
                self._server.server_close()
            raise
        uri = "carlearn://pair?" + urlencode(
            {"host": host, "port": port, "fp": fingerprint, "token": self._service.pair_token}
        )
        image = io.BytesIO()
        qrcode.make(uri).save(image)
        self.qr = "data:image/png;base64," + base64.b64encode(image.getvalue()).decode("ascii")
        self.address = f"{host}:{port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def update(self, jobs: list[dict[str, Any]], jobs_root: Path) -> None:
        library = []
        outbox = []
        with self._service.lock:
            for job in jobs:
                if job["status"] != "completed":
                    continue
                path = jobs_root / job["id"] / "course.clpkg"
                if not path.is_file():
                    continue
                self._service.jobs[job["id"]] = {
                    "id": job["id"],
                    "status": "completed",
                    "progress": 1.0,
                    "message": job["title"],
                    "packageReady": True,
                }
                self._service.packages[job["id"]] = path
                entry: dict[str, Any] = {key: job.get(key, "") for key in LISTING_KEYS}
                entry["sizeBytes"] = path.stat().st_size
                library.append(entry)
                if (job.get("delivery") or {}).get("state") in {"waiting", "transferring", "sent"}:
                    outbox.append(entry)
        with self._lock:
            self._library = library
            self._outbox = outbox

    def snapshot(self) -> dict[str, object]:
        return {"active": True, "address": self.address, "qr": self.qr, "paired": self._service.paired}

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=3)
        self._service.close()
