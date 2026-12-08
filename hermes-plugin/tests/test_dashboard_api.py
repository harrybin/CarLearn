from __future__ import annotations

import hashlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import carlearn
from carlearn.core.service import LearnOnTheRoadService
from carlearn.core.settings import Settings

from .conftest import MS_URL, FakeBuilder, sync_spawn

sys.modules.setdefault("_carlearn_plugin", carlearn)

from carlearn.dashboard import plugin_api  # noqa: E402


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, LearnOnTheRoadService]]:
    service = LearnOnTheRoadService(tmp_path / "data", Settings(), builder_factory=FakeBuilder, spawn=sync_spawn)
    monkeypatch.setattr(plugin_api, "service", lambda: service)
    app = FastAPI()
    app.include_router(plugin_api.router, prefix="/api/plugins/carlearn")
    with TestClient(app) as test_client:
        yield test_client, service


def test_full_app_flow(client: tuple[TestClient, LearnOnTheRoadService]) -> None:
    http, _service = client
    info = http.get("/api/plugins/carlearn/info").json()
    assert info["apiVersion"] == 1
    assert info["languages"]["de"] == "Deutsch"
    key = http.get("/api/plugins/carlearn/signing-key").json()
    assert key == info["signingKey"]
    assert set(key) == {"algorithm", "publicKey", "fingerprint"}
    assert info["allowedHosts"] == ["learn.microsoft.com"]

    job = http.post("/api/plugins/carlearn/jobs", json={"url": MS_URL}).json()
    assert job["language"] == "de"
    assert job["origin"] == "app"
    assert http.get(f"/api/plugins/carlearn/jobs/{job['id']}").json()["state"] == "succeeded"
    assert http.get("/api/plugins/carlearn/jobs").json()["jobs"][0]["id"] == job["id"]

    listing = http.get("/api/plugins/carlearn/packages").json()
    package = listing["packages"][0]
    assert listing["storage"]["count"] == 1
    assert "quotaBytes" in listing["storage"]
    assert package["id"] == job["id"]
    assert http.get(f"/api/plugins/carlearn/packages/{package['id']}").json()["title"] == "AB-730 Grundlagen"

    download = http.get(f"/api/plugins/carlearn/packages/{package['id']}/download")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/vnd.carlearn.package+zip"
    assert download.headers["x-content-sha256"] == package["sha256"] == hashlib.sha256(download.content).hexdigest()
    assert download.headers["cache-control"] == "no-store"

    assert http.delete(f"/api/plugins/carlearn/packages/{package['id']}").json() == {"ok": True}
    assert http.get(f"/api/plugins/carlearn/packages/{package['id']}/download").status_code == 404


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/packages/..%2F..%2Fkeys"),
        ("get", "/packages/0123/download"),
        ("delete", "/packages/zzz"),
        ("get", "/jobs/abc"),
        ("delete", "/jobs/0123456789abcdef0123456789abcdef"),
    ],
)
def test_bad_ids_are_404(client: tuple[TestClient, LearnOnTheRoadService], method: str, path: str) -> None:
    http, _ = client
    response = getattr(http, method)("/api/plugins/carlearn" + path)
    assert response.status_code == 404
    assert response.json().get("ok") is False or "detail" in response.json()


def test_job_validation(client: tuple[TestClient, LearnOnTheRoadService]) -> None:
    http, _ = client
    response = http.post("/api/plugins/carlearn/jobs", json={"url": "https://learn.microsoft.com/training/x"})
    assert response.status_code == 422
    assert response.json()["error"] == "language_required"
    response = http.post("/api/plugins/carlearn/jobs", json={"url": "https://169.254.169.254/latest"})
    assert response.status_code == 400
    assert response.json()["error"] == "url_rejected"
    assert http.post("/api/plugins/carlearn/jobs", json={"url": "x" * 3000}).status_code == 422


def test_cancel_job_via_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = LearnOnTheRoadService(tmp_path / "d", Settings(), builder_factory=FakeBuilder, spawn=lambda _t: None)
    monkeypatch.setattr(plugin_api, "service", lambda: service)
    app = FastAPI()
    app.include_router(plugin_api.router)
    http = TestClient(app)
    job = http.post("/jobs", json={"url": MS_URL, "language": "en"}).json()
    assert http.delete(f"/jobs/{job['id']}").json()["state"] == "queued"
    assert service.jobs._cancel_marker(job["id"]).exists()


def test_settings_and_service_from_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config: dict[str, Any] = {"plugins": {"entries": {"carlearn": {"settings": {"quota_mb": 300}}}}}
    module = type(sys)("hermes_cli.config")
    module.load_config_readonly = lambda: config  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "hermes_cli", type(sys)("hermes_cli"))
    monkeypatch.setitem(sys.modules, "hermes_cli.config", module)
    monkeypatch.setattr(carlearn, "data_dir", lambda: tmp_path)
    plugin_api._Holder.service = None
    first = plugin_api.service()
    assert first.settings.quota_mb == 300
    assert plugin_api.service() is first
    config["plugins"]["entries"]["carlearn"]["settings"]["model_backend"] = "hermes"
    second = plugin_api.service()
    assert second is not first
    assert second.settings.model_backend == "hermes"
    assert plugin_api._hermes_llm() is None  # agent.plugin_llm is not importable outside Hermes
    plugin_api._Holder.service = None


def test_unavailable_working_directory_is_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings.from_getter(lambda k, d: str(tmp_path / "nas") if k == "working_directory" else d)
    service = LearnOnTheRoadService(tmp_path / "data", settings, builder_factory=FakeBuilder, spawn=sync_spawn)
    monkeypatch.setattr(plugin_api, "service", lambda: service)
    app = FastAPI()
    app.include_router(plugin_api.router, prefix="/api/plugins/carlearn")
    with TestClient(app) as test_client:
        info = test_client.get("/api/plugins/carlearn/info")
        assert info.status_code == 200
        assert "nicht verfügbar" in info.json()["storage"]["error"]
        assert test_client.get("/api/plugins/carlearn/packages").status_code == 503
        job = test_client.post("/api/plugins/carlearn/jobs", json={"url": MS_URL, "language": "de"})
        assert job.status_code == 503
        assert job.json()["error"] == "workdir_unavailable"


def test_accept_language_selects_english(client: tuple[TestClient, LearnOnTheRoadService]) -> None:
    http, _service = client
    english = {"Accept-Language": "en-US,en;q=0.9"}
    info = http.get("/api/plugins/carlearn/info", headers=english).json()
    assert info["languages"]["de"] == "German"
    assert info["uiLanguage"] == "en"
    missing = http.get(f"/api/plugins/carlearn/jobs/{'0' * 32}", headers=english)
    assert missing.status_code == 404
    assert missing.json()["message"] == "Job not found."
    assert missing.headers["content-language"] == "en"
    assert http.get(f"/api/plugins/carlearn/jobs/{'0' * 32}").json()["message"] == "Auftrag nicht gefunden."

    job = http.post("/api/plugins/carlearn/jobs", json={"url": MS_URL, "uiLanguage": "en"}).json()
    assert job["uiLanguage"] == "en"
    assert job["message"] == "Waiting for a free build slot."
    assert http.get(f"/api/plugins/carlearn/jobs/{job['id']}").json()["message"] == "Available in LearnOnTheRoad."
    rejected = http.post("/api/plugins/carlearn/jobs", json={"url": "https://evil.example/x"}, headers=english)
    assert "not allowed" in rejected.json()["message"]
