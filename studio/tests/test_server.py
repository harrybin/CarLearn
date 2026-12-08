import base64
import io
import json
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import BaseServer

import pytest
import qrcode
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from learnontheroad_studio.crawler import CourseSource, UnitSource
from learnontheroad_studio.pipeline import BuildResult, ProgressEvent
from learnontheroad_studio.server import ExclusiveHTTPServer, StudioService, handler_for, print_qr, serve, tls_identity
from learnontheroad_studio.state import signing_key


def test_one_time_pairing_returns_trusted_key_and_new_token(tmp_path: Path) -> None:
    service = StudioService(tmp_path)
    try:
        assert not service.authorized("Bearer wrong")
        assert service.authorized("Bearer " + service.pair_token, pairing=True)
        paired = service.pair()
        public = Ed25519PublicKey.from_public_bytes(base64.b64decode(paired["publicKey"]))
        assert public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw) == (
            signing_key(tmp_path).public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        )
        assert paired["token"] != service.pair_token
        assert service.authorized("Bearer " + paired["token"])
        with pytest.raises(ValueError, match="already used"):
            service.pair()
    finally:
        service.close()


def test_tls_identity_persists(tmp_path: Path) -> None:
    first = tls_identity(tmp_path, "127.0.0.1")
    second = tls_identity(tmp_path, "127.0.0.1")
    assert first == second
    assert len(first[2]) == 64


@pytest.mark.parametrize("host", ["0.0.0.0", "8.8.8.8", "::1"])  # noqa: S104
def test_no_public_or_wildcard_listener(host: str) -> None:
    with pytest.raises(ValueError, match="private"):
        serve(host, 8765)


def test_second_studio_cannot_share_the_port_and_shows_no_qr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    holder = ExclusiveHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    try:
        with pytest.raises(RuntimeError, match="already in use"):
            serve("127.0.0.1", holder.server_address[1], root=tmp_path)
    finally:
        holder.server_close()
    assert "carlearn://pair" not in capsys.readouterr().out
    assert not (tmp_path / "pairing.uri").exists()


def request(service: StudioService, path: str, *, token: str | None = None, body: object = None) -> bytes:
    data = json.dumps(body).encode() if body is not None else b""
    authorization = f"Authorization: Bearer {token}\r\n" if token is not None else ""
    raw = (
        f"{'POST' if body is not None else 'GET'} {path} HTTP/1.0\r\n{authorization}Content-Length: {len(data)}\r\n\r\n"
    ).encode() + data

    handler_class = handler_for(service)
    handler = handler_class.__new__(handler_class)
    handler.rfile = io.BytesIO(raw)
    output = io.BytesIO()
    handler.wfile = output
    handler.client_address = ("127.0.0.1", 1234)
    handler.server = BaseServer(handler.client_address, handler_class)
    handler.close_connection = True
    handler.handle_one_request()
    return output.getvalue()


def test_http_auth_pairing_and_invalid_job(tmp_path: Path) -> None:
    service = StudioService(tmp_path)
    try:
        assert b"401" in request(service, "/jobs")
        response = request(service, "/pair", token=service.pair_token)
        assert b"200" in response
        assert b"publicKey" in response
        assert b"400" in request(service, "/pair", token=service.pair_token)
        assert b"404" in request(service, "/unknown", token=service.access_token)
        assert b"400" in request(
            service, "/jobs", token=service.access_token, body={"url": "https://evil.example/", "language": "de"}
        )
        assert b"400" in request(service, "/jobs", token=service.access_token, body={"url": 42})
        assert b"400" in request(
            service,
            "/jobs",
            token=service.access_token,
            body={"url": "https://learn.microsoft.com/x", "language": "fr"},
        )
    finally:
        service.close()


def test_job_progress_download_and_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = StudioService(tmp_path)
    monkeypatch.setattr(service.pool, "submit", lambda *args: None)
    try:
        response = request(
            service,
            "/jobs",
            token=service.access_token,
            body={"url": "https://learn.microsoft.com/de-de/x", "language": "de"},
        )
        assert b"202" in response
        job_id = next(iter(service.jobs))

        def build(url: str, language: str, directory: Path, **kwargs: object) -> BuildResult:
            callback = kwargs["progress"]
            assert callable(callback)
            callback(ProgressEvent("media", 50, "Halb fertig", message_key="media.chapter"))
            running = service.jobs[job_id]
            assert (running["stage"], running.get("messageKey"), running["message"]) == (
                "media",
                "media.chapter",
                "Halb fertig",
            )
            path = directory / "course.clpkg"
            path.write_bytes(b"real-test-package")
            return BuildResult(path, "a" * 64, "Test", language, 1000, 1)

        monkeypatch.setattr("learnontheroad_studio.server.build_package", build)
        service._build(job_id, "https://learn.microsoft.com/de-de/x", "de", tmp_path / "jobs" / job_id)
        assert b'"completed"' in request(service, "/jobs/" + job_id, token=service.access_token)
        assert b"real-test-package" in request(service, "/jobs/" + job_id + "/package", token=service.access_token)
        assert b"404" in request(service, "/jobs/missing", token=service.access_token)
    finally:
        service.close()
    recovered = StudioService(tmp_path)
    try:
        assert recovered.jobs[job_id]["status"] == "completed"
        assert recovered.access_token == service.access_token
    finally:
        recovered.close()


def test_job_failure_is_explicit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = StudioService(tmp_path)
    monkeypatch.setattr(service.pool, "submit", lambda *args: None)

    def fail(*args: object, **kwargs: object) -> BuildResult:
        raise RuntimeError("Copilot authentication failed")

    monkeypatch.setattr("learnontheroad_studio.server.build_package", fail)
    try:
        job = service.submit("https://learn.microsoft.com/de-de/x", "de")
        service._build(job["id"], "https://learn.microsoft.com/de-de/x", "de", tmp_path / "jobs" / job["id"])
        assert service.jobs[job["id"]]["status"] == "failed"
        assert service.jobs[job["id"]]["message"] == "Copilot authentication failed"
    finally:
        service.close()


def test_preview_is_available_before_submitting_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = "https://learn.microsoft.com/de-de/test"
    source = CourseSource(url, "Test course", "Skills 25\u201330%", [UnitSource(url, "Unit", "Actual content")])
    monkeypatch.setattr("learnontheroad_studio.server.LearnCrawler.crawl", lambda self, url: source)
    service = StudioService(tmp_path)
    try:
        response = request(service, "/preview", token=service.access_token, body={"url": url, "language": "de"})
        assert b"200" in response
        assert b'"chapterCount": 1' in response
        assert b'"estimatedDurationMinutes": 1' in response
        assert service.jobs == {}
    finally:
        service.close()


def test_idempotent_submissions_survive_restart_and_do_not_duplicate_ai_jobs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://learn.microsoft.com/de-de/test"
    service = StudioService(tmp_path)
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(service.pool, "submit", lambda *args: calls.append(args))
    try:
        first = service.submit(url, "de", "selected-model", "unique-request")
        second = service.submit(url, "de", "selected-model", "unique-request")
        assert second["id"] == first["id"]
        assert len(calls) == 1
        assert calls[0][5:] == ("selected-model", None, None, "")
        with pytest.raises(ValueError, match="another request"):
            service.submit(url, "en", "selected-model", "unique-request")
    finally:
        service.close()
    recovered = StudioService(tmp_path)
    monkeypatch.setattr(recovered.pool, "submit", lambda *args: calls.append(args))
    try:
        assert recovered.submit(url, "de", "selected-model", "unique-request")["id"] == first["id"]
        assert len(calls) == 1
        assert recovered.jobs[first["id"]]["status"] == "failed"
    finally:
        recovered.close()


def test_authoring_instructions_reach_the_build_and_change_idempotency(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://learn.microsoft.com/de-de/test"
    service = StudioService(tmp_path)
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(service.pool, "submit", lambda *args: calls.append(args))
    try:
        job = service.submit(url, "de", "auto", "key-a", instructions=" Kurze Kapitel ")
        assert calls[0][-1] == "Kurze Kapitel"
        request = json.loads((tmp_path / "jobs" / job["id"] / "request.json").read_text())
        assert request["instructions"] == "Kurze Kapitel"
        with pytest.raises(ValueError, match="another request"):
            service.submit(url, "de", "auto", "key-a", instructions="Mehr Beispiele")
        with pytest.raises(ValueError, match="2000"):
            service.submit(url, "de", "auto", instructions="x" * 2001)
    finally:
        service.close()


def test_qr_prints_on_windows_legacy_console_encoding() -> None:
    qr = qrcode.QRCode()
    qr.add_data("carlearn://pair?host=127.0.0.1")
    buffer = io.BytesIO()
    output = io.TextIOWrapper(buffer, encoding="cp1252")
    print_qr(qr.get_matrix(), output)
    assert b"##" in buffer.getvalue()
    assert buffer.getvalue().isascii()
