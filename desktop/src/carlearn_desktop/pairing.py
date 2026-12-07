"""Opt-in LAN sharing using Studio's pinned, authenticated HTTPS protocol."""

import base64
import io
import ipaddress
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import qrcode
from carlearn_studio.server import StudioService, handler_for, tls_identity
from carlearn_studio.state import signing_key


def validate_host(host: str) -> str:
    address = ipaddress.IPv4Address(host)
    if (
        not address.is_private
        or address.is_loopback
        or address.is_unspecified
        or address.is_link_local
        or address.is_multicast
    ):
        raise ValueError("Choose this PC's private Wi-Fi IPv4 address (for example 192.168.1.20)")
    return str(address)


class PairingServer:
    def __init__(self, root: Path, host: str, port: int = 8765) -> None:
        host = validate_host(host)
        if not 1024 <= port <= 65535:
            raise ValueError("Port must be 1024-65535")
        signing_key(root)
        cert, key, fingerprint = tls_identity(root, host)
        self._service = StudioService(root)
        self._library: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        parent = handler_for(self._service)
        owner = self

        class Handler(parent):  # type: ignore[misc, valid-type]
            def log_message(self, format: str, *args: object) -> None:
                # Never log Authorization headers or pairing URIs.
                pass

            def do_POST(self) -> None:
                self._json(405, {"error": "Desktop sharing is read-only"})

            def do_GET(self) -> None:
                if self.path == "/library":
                    if not owner._service.authorized(self.headers.get("Authorization")):
                        self._json(401, {"error": "Unauthorized"})
                        return
                    with owner._lock:
                        self._json(200, {"packages": owner._library.copy()})
                    return
                super().do_GET()

        handler: type[BaseHTTPRequestHandler] = Handler
        try:
            self._server = ThreadingHTTPServer((host, port), handler)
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
                library.append(
                    {key: job[key] for key in ("id", "title", "language", "chapterCount", "durationMs", "sha256")}
                )
        with self._lock:
            self._library = library

    def snapshot(self) -> dict[str, object]:
        return {"active": True, "address": self.address, "qr": self.qr, "paired": self._service.paired}

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=3)
        self._service.close()
