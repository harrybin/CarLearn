import io
import json
import runpy
import socket
import ssl
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import psutil
import pytest
from learnontheroad_studio.pipeline import BuildResult, ProgressEvent

from learnontheroad_desktop import credentials, i18n, worker
from learnontheroad_desktop.controller import (
    Bridge,
    Controller,
    close_allowed,
    terminate_worker,
    validate_exam_code,
    validate_instructions,
    validate_request,
    validate_source_url,
    validate_title,
)
from learnontheroad_desktop.network import candidate_hosts
from learnontheroad_desktop.pairing import PairingServer, validate_host

URL = "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/2-introduction-cloud-compute"


@pytest.fixture(autouse=True)
def german_system(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests must not depend on the Windows display language of the machine running them."""
    monkeypatch.setattr(i18n, "system_language", lambda: "de")
    i18n.set_language("de")


@pytest.mark.parametrize(
    "url,language",
    [
        ("file:///C:/secret", "de"),
        ("https://learn.microsoft.com.evil.test/", "de"),
        (URL, "fr"),
        (URL + "x" * 2048, "de"),
    ],
)
def test_invalid_requests_are_rejected(url: str, language: str) -> None:
    with pytest.raises(ValueError):
        validate_request(url, language)


@pytest.mark.parametrize("host", ["0.0.0.0", "127.0.0.1", "8.8.8.8", "224.0.0.1", "169.254.0.2", "::1"])
def test_sharing_requires_specific_private_wifi_address(host: str) -> None:
    with pytest.raises(ValueError):
        validate_host(host)


def _nic(*addresses: str) -> list[Any]:
    return [SimpleNamespace(family=socket.AF_INET, address=address) for address in addresses]


def test_host_candidates_prefer_gateway_lan_and_skip_virtual_or_invalid() -> None:
    addresses = {
        "vEthernet (WSL (Hyper-V firewall))": _nic("172.18.160.1"),
        "WLAN": _nic("192.168.178.127"),
        "Ethernet": _nic("192.168.178.162"),
        "Loopback Pseudo-Interface 1": _nic("127.0.0.1"),
        "Bluetooth-Netzwerkverbindung": _nic("169.254.155.223"),
        "OpenVPN TAP": _nic("10.8.0.2"),
        "Public": _nic("8.8.4.4"),
        "Down": _nic("192.168.5.5"),
    }
    stats = {name: SimpleNamespace(isup=name != "Down") for name in addresses}
    hosts = candidate_hosts(addresses, stats, route=lambda: "192.168.178.162")
    assert [(host["address"], host["kind"], host["gateway"]) for host in hosts] == [
        ("192.168.178.162", "ethernet", True),
        ("192.168.178.127", "wlan", False),
        ("10.8.0.2", "virtual", False),
        ("172.18.160.1", "virtual", False),
    ]
    without_route = candidate_hosts(addresses, stats, route=lambda: None)
    assert without_route[0]["address"] == "192.168.178.127"


def test_pairing_without_address_uses_best_detected_host(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    started: list[str] = []

    class Server:
        address = "192.168.178.162:8765"

        def __init__(self, root: Path, host: str, **kwargs: Any) -> None:
            started.append(host)

        def update(self, jobs: list[dict[str, Any]], root: Path) -> None:
            pass

    monkeypatch.setattr("learnontheroad_desktop.controller.PairingServer", Server)
    monkeypatch.setattr(
        "learnontheroad_desktop.controller.candidate_hosts",
        lambda: [{"address": "192.168.178.162"}, {"address": "10.0.0.2"}],
    )
    controller = Controller(tmp_path)
    controller.start_pairing("  ")
    controller._pairing = None
    controller.start_pairing(" 10.0.0.9 ")
    controller._pairing = None
    monkeypatch.setattr("learnontheroad_desktop.controller.candidate_hosts", lambda: [])
    with pytest.raises(ValueError, match="Erweitert"):
        controller.start_pairing()
    assert started == ["192.168.178.162", "10.0.0.9"]


def test_vault_never_returns_secret_through_bridge(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class Vault:
        value: str | None = None

        def get_password(self, *_: str) -> str | None:
            return self.value

        def set_password(self, service: str, account: str, value: str) -> None:
            self.value = value

        def delete_password(self, *_: str) -> None:
            self.value = None

    backend = Vault()
    monkeypatch.setattr(credentials, "vault", lambda: backend)
    bridge = Bridge(Controller(tmp_path))
    assert bridge.save_token("test-only-secret") is None
    assert backend.value == "test-only-secret"
    assert "test-only-secret" not in json.dumps(bridge.get_snapshot())
    assert list(tmp_path.rglob("*secret*")) == []
    bridge.delete_token()
    assert backend.value is None
    with pytest.raises(ValueError):
        bridge.save_token("not a token")


def test_worker_uses_vault_token_and_redacts_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "test-only-worker-secret"
    monkeypatch.setattr(worker, "read_token", lambda: secret)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    (tmp_path / "request.json").write_text(json.dumps({"url": URL, "language": "en"}))

    def fail(*args: Any, **kwargs: Any) -> None:
        import os

        assert os.environ["COPILOT_GITHUB_TOKEN"] == secret
        raise RuntimeError(f"failure with {secret} and Bearer other-secret")

    monkeypatch.setattr("learnontheroad_studio.pipeline.build_package", fail)
    monkeypatch.setenv("COPILOT_GITHUB_TOKEN", "")
    assert worker.run_worker(tmp_path) == 1
    event = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert event["kind"] == "error"
    assert secret not in event["message"]
    assert "other-secret" not in event["message"]
    assert "RuntimeError" in event["message"]


def test_worker_emits_chapter_progress_and_completed_metadata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(worker, "read_token", lambda: None)
    (tmp_path / "cancel.request").touch()
    (tmp_path / "request.json").write_text(json.dumps({"url": URL, "language": "en"}))

    def build(url: str, language: str, out: Path, **kwargs: Any) -> BuildResult:
        assert kwargs["cancel"].wait(timeout=2)
        assert kwargs["ui_language"] == "de"
        kwargs["progress"](ProgressEvent("media", 75, "Chapter 1/2", 1, 2))
        return BuildResult(out / "course.clpkg", "a" * 64, "Cloud", "en", 1000, 2)

    monkeypatch.setattr("learnontheroad_studio.pipeline.build_package", build)
    assert worker.run_worker(tmp_path) == 0
    start, progress, result = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert start["stage"] == "start"
    assert (progress["completed"], progress["total"], progress["stage"]) == (1, 2, "media")
    assert (result["title"], result["chapterCount"]) == ("Cloud", 2)


def test_worker_transports_phase_params_and_timing_messages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    params = {
        "phase": "synthesis",
        "phaseCompleted": 3,
        "phaseTotal": 12,
        "chapter": 5,
        "title": "Speech",
        "elapsedMs": 1400,
        "etaSeconds": -1,
        "draftsCompleted": 4,
        "mediaCompleted": 1,
    }
    monkeypatch.setattr(worker, "read_token", lambda: None)
    (tmp_path / "request.json").write_text(json.dumps({"url": URL, "language": "en"}))

    def build(url: str, language: str, out: Path, **kwargs: Any) -> BuildResult:
        kwargs["progress"](ProgressEvent("media", 50, "Synthesis took 1.4s", 1, 8, "phase.synthesis", params))
        return BuildResult(out / "course.clpkg", "a" * 64, "Cloud", "en", 1000, 8)

    monkeypatch.setattr("learnontheroad_studio.pipeline.build_package", build)
    assert worker.run_worker(tmp_path) == 0
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert events[1]["params"] == params
    assert events[1]["message"] == "Synthesis took 1.4s"
    assert events[-1]["kind"] == "result"


@pytest.mark.parametrize("entry", ["function", "module", "frozen"])
def test_freeze_support_dispatches_child_before_argument_parsing(monkeypatch: pytest.MonkeyPatch, entry: str) -> None:
    from learnontheroad_desktop import app

    class ChildDispatched(Exception):
        pass

    def dispatch() -> None:
        raise ChildDispatched

    def unexpected_parser(*args: Any, **kwargs: Any) -> None:
        pytest.fail("Multiprocessing child entered desktop argument parsing")

    monkeypatch.setattr("multiprocessing.freeze_support", dispatch)
    monkeypatch.setattr("argparse.ArgumentParser", unexpected_parser)
    with pytest.raises(ChildDispatched):
        if entry == "module":
            runpy.run_module("learnontheroad_desktop", run_name="__main__")
        elif entry == "frozen":
            runpy.run_path(app.__file__, run_name="__main__")
        else:
            app.main()


class Process:
    def __init__(self, events: list[dict[str, Any]], *, code: int = 0, block: bool = False) -> None:
        self.stdout = io.StringIO("".join(json.dumps(event) + "\n" for event in events))
        self.stdin = io.StringIO()
        self.code = code
        self.done = threading.Event()
        if not block:
            self.done.set()

    def wait(self, timeout: float | None = None) -> int:
        if not self.done.wait(timeout):
            raise subprocess.TimeoutExpired("fake-worker", timeout)
        return self.code

    def poll(self) -> int | None:
        return self.code if self.done.is_set() else None

    def terminate(self) -> None:
        self.code = 1
        self.done.set()


def test_cancel_restart_and_resume_preserve_request(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    process = Process([], block=True)
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: process)
    controller = Controller(tmp_path)
    job = controller.start(URL, "en", chapter_parallelism=5)
    with pytest.raises(ValueError, match="bereits"):
        controller.start(URL, "de")
    controller.cancel(job["id"])
    assert (controller.jobs_root / job["id"] / "cancel.request").is_file()
    process.done.set()
    controller._reader.join(timeout=3)
    assert controller.snapshot()["jobs"][0]["status"] == "cancelled"
    restored = Controller(tmp_path)
    process = Process([{"kind": "error", "message": "Test failure"}], code=1)
    resumed = restored.resume(job["id"])
    assert not (restored.jobs_root / job["id"] / "cancel.request").exists()
    restored._reader.join(timeout=3)
    assert resumed["id"] == job["id"]
    state = restored.snapshot()["jobs"][0]
    assert state["url"] == URL
    assert state["status"] == "failed"
    assert state["message"] == "Test failure"
    assert state["resumed"] is True
    assert state["chapterParallelism"] == 5
    assert json.loads((restored.jobs_root / job["id"] / "request.json").read_text())["chapterParallelism"] == 5
    assert state["startedAt"] <= state["updatedAt"]


def test_discard_forgets_only_unfinished_jobs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    process = Process([], block=True)
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: process)
    controller = Controller(tmp_path)
    job = controller.start(URL, "en")
    with pytest.raises(ValueError, match="Nur unterbrochene"):
        controller.discard(job["id"])
    controller.cancel(job["id"])
    process.done.set()
    controller._reader.join(timeout=3)
    assert controller.discard(job["id"]) == {"url": URL, "language": "en", "voice": "female"}
    assert controller.snapshot()["jobs"] == []
    assert not (controller.jobs_root / job["id"]).exists()
    assert Controller(tmp_path).snapshot()["jobs"] == []


def test_status_save_retries_while_file_is_briefly_locked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    controller = Controller(tmp_path)
    job = {"id": "b" * 32, "status": "failed", "created": ""}
    (controller.jobs_root / job["id"]).mkdir()
    original = Path.replace
    failures = iter([True, True])

    def flaky(self: Path, target: Path) -> Path:
        if next(failures, False):
            raise PermissionError(5, "Access is denied")
        return original(self, target)

    monkeypatch.setattr(Path, "replace", flaky)
    controller._save(job)
    assert json.loads((controller.jobs_root / job["id"] / "status.json").read_text())["status"] == "failed"


def test_progress_params_expose_sanitized_course_and_chapter_titles(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    event = {
        "kind": "progress",
        "stage": "media",
        "progress": 50,
        "completed": 0,
        "total": 8,
        "message": "Sprache wird offline erzeugt",
        "params": {"course": "Azure\n  Grundlagen", "title": "Kapitel " + "x" * 400},
    }
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: Process([event]))
    controller = Controller(tmp_path)
    controller.start(URL, "de")
    controller._reader.join(timeout=3)
    state = controller.snapshot()["jobs"][0]
    assert state["courseTitle"] == "Azure Grundlagen"
    assert len(state["currentTitle"]) == 200


def test_restart_marks_running_as_interrupted(tmp_path: Path) -> None:
    job_id = "a" * 32
    directory = tmp_path / "desktop-jobs" / job_id
    directory.mkdir(parents=True)
    (directory / "status.json").write_text(json.dumps({"id": job_id, "status": "running", "created": ""}))
    controller = Controller(tmp_path)
    assert controller.snapshot()["jobs"][0]["status"] == "interrupted"
    assert json.loads((directory / "status.json").read_text())["status"] == "interrupted"


def test_phase_transport_persists_counters_logs_timings_and_clears_stale_resume_eta(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    params = {
        "phase": "synthesis",
        "phaseCompleted": 2,
        "phaseTotal": 10,
        "chapter": 5,
        "elapsedMs": 2000,
        "etaSeconds": 8,
        "draftsCompleted": 4,
        "mediaCompleted": 1,
    }
    event = {
        "kind": "progress",
        "stage": "media",
        "progress": 45,
        "completed": 1,
        "total": 8,
        "message": "Speech segments",
        "params": {**params, "title": "Chapter five"},
    }
    timing = {
        **event,
        "key": "phase.encode",
        "message": "Synthesis took 2s",
        "params": {"phase": "encode", "chapter": 5, "elapsedMs": 0, "etaSeconds": -1},
    }
    monkeypatch.setattr(
        "learnontheroad_desktop.controller.subprocess.Popen",
        lambda *args, **kwargs: Process([event, timing, {"kind": "error", "message": "Retry me"}], code=1),
    )
    controller = Controller(tmp_path)
    controller.start(URL, "en")
    controller._reader.join(timeout=3)
    saved = Controller(tmp_path).snapshot()["jobs"][0]
    assert saved["progressParams"] == {
        **timing["params"],
        "draftsCompleted": 4,
        "mediaCompleted": 1,
    }
    assert "phaseCompleted" not in saved["progressParams"]
    assert any("Synthesis took 2s" in line for line in controller.snapshot()["logs"])
    process = Process([], block=True)
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: process)
    try:
        resumed = controller.resume(saved["id"])
        assert resumed["progressParams"] == {}
    finally:
        process.done.set()
        controller._reader.join(timeout=3)


@pytest.mark.parametrize(
    "params,expected",
    [
        (
            {
                "phase": "synthesis",
                "phaseCompleted": 3,
                "phaseTotal": 12,
                "chapter": 5,
                "elapsedMs": 1400,
                "etaSeconds": 0,
                "draftsCompleted": 4,
                "mediaCompleted": 1,
            },
            {
                "phase": "synthesis",
                "phaseCompleted": 3,
                "phaseTotal": 12,
                "chapter": 5,
                "elapsedMs": 1400,
                "etaSeconds": 0,
                "draftsCompleted": 4,
                "mediaCompleted": 1,
            },
        ),
        (
            {
                "phase": "unknown",
                "phaseCompleted": True,
                "phaseTotal": "12",
                "chapter": -1,
                "elapsedMs": -1,
                "etaSeconds": -2,
                "draftsCompleted": -1,
                "mediaCompleted": 1.5,
            },
            {},
        ),
        (
            {"phase": "chapter", "chapter": 0, "title": "", "phaseCompleted": 2, "phaseTotal": 8},
            {"phase": "chapter", "chapter": 0, "phaseCompleted": 2, "phaseTotal": 8},
        ),
        ({"phase": "draft", "etaSeconds": -1}, {"phase": "draft", "etaSeconds": -1}),
        ({}, {}),
    ],
)
def test_phase_transport_roundtrips_valid_metrics_and_rejects_invalid_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, params: dict[str, Any], expected: dict[str, Any]
) -> None:
    event = {
        "kind": "progress",
        "stage": "media",
        "progress": 45,
        "completed": 1,
        "total": 8,
        "message": "Phase progress",
        "params": params,
    }
    monkeypatch.setattr(
        "learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: Process([event], code=1)
    )
    controller = Controller(tmp_path)
    controller.start(URL, "en")
    controller._reader.join(timeout=3)
    assert Controller(tmp_path).snapshot()["jobs"][0]["progressParams"] == expected


def test_worker_exit_without_result_is_not_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: Process([]))
    controller = Controller(tmp_path)
    controller.start(URL, "en")
    controller._reader.join(timeout=3)
    assert controller.snapshot()["jobs"][0]["status"] == "failed"


def test_shutdown_terminates_only_dedicated_worker_descendants() -> None:
    child_script = "import time; time.sleep(60)"
    parent_script = (
        "import subprocess,sys,time; "
        f"child=subprocess.Popen([sys.executable, '-c', {child_script!r}]); "
        "print(child.pid, flush=True); time.sleep(60)"
    )
    process = subprocess.Popen(  # noqa: S603
        [sys.executable, "-c", parent_script], stdout=subprocess.PIPE, text=True
    )
    assert process.stdout is not None
    try:
        child_id = int(process.stdout.readline())
        assert psutil.pid_exists(child_id)
        terminate_worker(process)
        assert process.wait(timeout=5) != 0
        assert not psutil.pid_exists(child_id)
    finally:
        if process.poll() is None:
            terminate_worker(process)
        process.stdout.close()


def test_shutdown_removes_speech_pool_children_but_preserves_another_job_tree() -> None:
    script = """
import json
import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor

if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(time.sleep, 60) for _ in range(2)]
        print(json.dumps([child.pid for child in multiprocessing.active_children()]), flush=True)
        time.sleep(60)
"""
    processes: list[subprocess.Popen[str]] = []
    try:
        for _ in range(2):
            processes.append(
                subprocess.Popen(  # noqa: S603
                    [sys.executable, "-c", script], stdout=subprocess.PIPE, text=True
                )
            )
        target, unrelated = processes
        assert target.stdout is not None
        assert unrelated.stdout is not None
        target_children = json.loads(target.stdout.readline())
        unrelated_children = json.loads(unrelated.stdout.readline())
        assert len(target_children) == len(unrelated_children) == 2
        assert all(psutil.pid_exists(pid) for pid in [*target_children, *unrelated_children])

        terminate_worker(target)

        assert target.wait(timeout=5) != 0
        assert all(not psutil.pid_exists(pid) for pid in target_children)
        assert unrelated.poll() is None
        assert all(psutil.pid_exists(pid) for pid in unrelated_children)
    finally:
        for process in processes:
            if process.poll() is None:
                terminate_worker(process)
            process.wait(timeout=10)
            if process.stdout is not None:
                process.stdout.close()


def test_close_requests_cancellation_before_forcing_only_its_worker_tree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class HungProcess(Process):
        def wait(self, timeout: float | None = None) -> int:
            if timeout == 5 and not self.done.is_set():
                raise subprocess.TimeoutExpired("fake-worker", timeout)
            return super().wait(timeout)

    process = HungProcess([], block=True)
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: process)
    controller = Controller(tmp_path)
    job = controller.start(URL, "en")
    terminated: list[Any] = []

    def terminate(owned: Any) -> None:
        assert (controller.jobs_root / job["id"] / "cancel.request").is_file()
        terminated.append(owned)
        owned.terminate()

    monkeypatch.setattr("learnontheroad_desktop.controller.terminate_worker", terminate)
    controller.close()
    assert terminated == [process]
    assert controller.snapshot()["jobs"][0]["status"] == "cancelled"


def test_worker_can_load_native_modules_with_cancellation_monitor(tmp_path: Path) -> None:
    (tmp_path / "request.json").write_text(json.dumps({"url": URL, "language": "en"}))
    (tmp_path / "cancel.request").touch()
    script = """
import sys
from pathlib import Path
from learnontheroad_desktop import worker
from learnontheroad_studio import pipeline
worker.read_token = lambda: None
def build(*args, **kwargs):
    import numpy
    assert numpy.__version__
    assert kwargs["cancel"].wait(timeout=3), "Cancellation marker was not observed"
    raise RuntimeError("Requested cancellation after native import")
pipeline.build_package = build
raise SystemExit(worker.run_worker(Path(sys.argv[1])))
"""
    process = subprocess.Popen(  # noqa: S603
        [sys.executable, "-c", script, str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.wait(timeout=60) == 1
        output, error = process.communicate(timeout=5)
        assert "Requested cancellation after native import" in output, error
    finally:
        if process.poll() is None:
            terminate_worker(process)
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()


def test_finished_package_survives_restart(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def start(command: list[str], **kwargs: Any) -> Process:
        (Path(command[-1]) / "course.clpkg").write_bytes(b"test-package")
        return Process(
            [{"kind": "result", "title": "Cloud", "chapterCount": 1, "durationMs": 1000, "sha256": "a" * 64}]
        )

    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", start)
    controller = Controller(tmp_path)
    controller.start(URL, "en")
    controller._reader.join(timeout=3)
    assert Controller(tmp_path).snapshot()["jobs"][0]["status"] == "completed"


def test_https_library_auth_pair_once_and_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("learnontheroad_desktop.pairing.validate_host", lambda host: "127.0.0.1")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    events: list[str] = []
    server = PairingServer(tmp_path, "127.0.0.1", port, on_event=lambda kind: events.append(kind))
    job_id = "a" * 32
    package_dir = tmp_path / "desktop-jobs" / job_id
    package_dir.mkdir(parents=True)
    (package_dir / "course.clpkg").write_bytes(b"test-package")
    job = {
        "id": job_id,
        "status": "completed",
        "title": "Test",
        "language": "de",
        "chapterCount": 1,
        "durationMs": 1000,
        "sha256": "a" * 64,
    }
    server.update([job, {**job, "id": "b" * 32, "status": "cancelled"}], package_dir.parent)
    try:
        context = ssl.create_default_context(cafile=str(tmp_path / "tls.pem"))
        with httpx.Client(base_url=f"https://127.0.0.1:{port}", verify=context, trust_env=False) as client:
            assert client.get("/library").status_code == 401
            assert client.get(f"/jobs/{job_id}/package").status_code == 401
            paired = client.get("/pair", headers={"Authorization": "Bearer " + server._service.pair_token})
            assert paired.status_code == 200
            assert events == ["paired"]
            assert (
                client.get("/pair", headers={"Authorization": "Bearer " + server._service.pair_token}).status_code
                == 400
            )
            assert client.get("/pair").status_code == 401
            assert events == ["paired"]
            headers = {"Authorization": "Bearer " + paired.json()["token"]}
            library = client.get("/library", headers=headers).json()["packages"]
            assert [entry["id"] for entry in library] == [job_id]
            assert client.get(f"/jobs/{job_id}/package", headers=headers).content == b"test-package"
            assert client.post("/jobs", json={"url": URL}, headers=headers).status_code == 405
    finally:
        server.close()


def _completed_job(root: Path, job_id: str = "c" * 32) -> str:
    directory = root / "desktop-jobs" / job_id
    directory.mkdir(parents=True)
    (directory / "course.clpkg").write_bytes(b"x" * 200_000)
    job = {
        "id": job_id,
        "status": "completed",
        "created": "",
        "url": URL,
        "title": "GitHub Actions",
        "examCode": "GH-200",
        "language": "de",
        "chapterCount": 2,
        "durationMs": 1000,
        "sha256": "a" * 64,
    }
    (directory / "status.json").write_text(json.dumps(job))
    return job_id


def test_send_to_phone_outbox_transfer_and_pairing_survive_restart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import functools

    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    monkeypatch.setattr("learnontheroad_desktop.pairing.validate_host", lambda host: "127.0.0.1")
    monkeypatch.setattr("learnontheroad_desktop.controller.candidate_hosts", lambda: [{"address": "127.0.0.1"}])
    monkeypatch.setattr("learnontheroad_desktop.controller.PairingServer", functools.partial(PairingServer, port=port))
    job_id = _completed_job(tmp_path)
    controller = Controller(tmp_path)
    assert controller.send_to_phone(job_id) == {"phonePaired": False}
    assert controller.snapshot()["pairing"]["active"] is True
    pin = (tmp_path / "tls.pem").read_bytes()
    context = ssl.create_default_context(cafile=str(tmp_path / "tls.pem"))
    base = f"https://127.0.0.1:{port}"
    try:
        with httpx.Client(base_url=base, verify=context, trust_env=False) as phone:
            assert phone.get("/outbox").status_code == 401
            pair_token = controller._pairing._service.pair_token  # type: ignore[union-attr]
            token = phone.get("/pair", headers={"Authorization": "Bearer " + pair_token}).json()["token"]
            headers = {"Authorization": "Bearer " + token}
            assert controller.snapshot()["pairing"]["phonePaired"] is True
            outbox = phone.get("/outbox", headers=headers).json()["packages"]
            assert [(item["id"], item["examCode"], item["sizeBytes"]) for item in outbox] == [
                (job_id, "GH-200", 200_000)
            ]
            assert len(phone.get(f"/jobs/{job_id}/package", headers=headers).content) == 200_000
            assert controller.snapshot()["jobs"][0]["delivery"]["state"] == "sent"
            assert phone.post(f"/outbox/{'d' * 32}/received", json={}, headers=headers).status_code == 404
            assert phone.post(f"/outbox/{job_id}/received", json={}, headers=headers).status_code == 204
            assert controller.snapshot()["jobs"][0]["delivery"]["state"] == "received"
            assert phone.get("/outbox", headers=headers).json()["packages"] == []
    finally:
        controller.close()
    restarted = Controller(tmp_path)
    assert restarted.snapshot()["pairing"] == {"active": False, "phonePaired": True, "phoneSeen": ANY_TEXT}
    restarted.send_to_phone(job_id)
    try:
        # Same certificate pin and lasting token: the phone does not need to scan again.
        assert (tmp_path / "tls.pem").read_bytes() == pin
        with httpx.Client(base_url=base, verify=context, trust_env=False) as phone:
            assert [item["id"] for item in phone.get("/outbox", headers=headers).json()["packages"]] == [job_id]
    finally:
        restarted.close()
    restarted.forget_phone()
    assert not (tmp_path / "access.token").exists()
    assert Controller(tmp_path).snapshot()["pairing"]["phonePaired"] is False


class _AnyText(str):
    def __eq__(self, other: object) -> bool:
        return isinstance(other, str) and bool(other)

    __hash__ = str.__hash__


ANY_TEXT = _AnyText()


@pytest.mark.skipif(sys.platform != "win32", reason="SO_EXCLUSIVEADDRUSE is Windows-specific")
def test_second_server_cannot_share_the_port(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("learnontheroad_desktop.pairing.validate_host", lambda host: "127.0.0.1")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    first = PairingServer(tmp_path, "127.0.0.1", port)
    try:
        with pytest.raises(OSError):
            PairingServer(tmp_path, "127.0.0.1", port)
    finally:
        first.close()


def test_closing_needs_confirmation_only_while_producing() -> None:
    asked: list[str] = []
    assert close_allowed(None, lambda message: asked.append(message) or False)
    assert not close_allowed("GH-200 Actions", lambda message: asked.append(message) or False)
    assert len(asked) == 1 and "GH-200 Actions" in asked[0]


@pytest.mark.parametrize("code", ["GH200", "gh-2000x", "TOOLONG-200", "G-200"])
def test_invalid_exam_codes_are_rejected(code: str) -> None:
    with pytest.raises(ValueError, match="GH-200"):
        validate_exam_code(code)


def test_identity_validation_normalizes_input() -> None:
    assert validate_exam_code(" ab-730 ") == "AB-730"
    assert validate_exam_code("") == ""
    assert validate_exam_code(None) is None
    assert validate_title("  GitHub \t Actions ") == "GitHub Actions"
    assert validate_title("   ") is None
    for title in ("x" * 201, "Bad\x00Title"):
        with pytest.raises(ValueError):
            validate_title(title)


def test_title_and_exam_code_overrides_reach_worker_and_survive_resume(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: Process([]))
    controller = Controller(tmp_path)
    job = controller.start(URL, "de", title=" Meine Actions ", exam_code="gh-200")
    controller._reader.join(timeout=3)
    request_path = controller.jobs_root / job["id"] / "request.json"
    assert json.loads(request_path.read_text()) == {
        "url": URL,
        "language": "de",
        "uiLanguage": "de",
        "chapterParallelism": 2,
        "voice": "male",
        "title": "Meine Actions",
        "examCode": "GH-200",
    }
    request_path.unlink()
    resumed = Controller(tmp_path)
    resumed.resume(job["id"])
    resumed._reader.join(timeout=3)
    assert json.loads(request_path.read_text())["examCode"] == "GH-200"
    plain = Controller(tmp_path)
    plain._jobs.clear()
    plain_job = plain.start(URL, "de")
    assert json.loads((plain.jobs_root / plain_job["id"] / "request.json").read_text()) == {
        "url": URL,
        "language": "de",
        "uiLanguage": "de",
        "chapterParallelism": 2,
        "voice": "male",
    }


def test_voice_choice_is_validated_and_kept_on_resume(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Stimme"):
        Controller(tmp_path).start(URL, "de", voice="robot")
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: Process([]))
    controller = Controller(tmp_path)
    job = controller.start(URL, "de", voice="female")
    controller._reader.join(timeout=3)
    request_path = controller.jobs_root / job["id"] / "request.json"
    assert json.loads(request_path.read_text())["voice"] == "female"
    request_path.unlink()
    resumed = Controller(tmp_path)
    resumed.resume(job["id"])
    resumed._reader.join(timeout=3)
    assert json.loads(request_path.read_text())["voice"] == "female"


def test_jobs_without_stored_voice_resume_with_studio_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: Process([]))
    controller = Controller(tmp_path)
    job = controller.start(URL, "en")
    controller._reader.join(timeout=3)
    status_path = controller.jobs_root / job["id"] / "status.json"
    legacy = json.loads(status_path.read_text())
    legacy.pop("voice")
    status_path.write_text(json.dumps(legacy))
    restored = Controller(tmp_path)
    restored.resume(job["id"])
    restored._reader.join(timeout=3)
    assert "voice" not in json.loads((restored.jobs_root / job["id"] / "request.json").read_text())


@pytest.mark.parametrize("value", [1, 6, True, 3.5, "4"])
def test_invalid_parallelism_is_rejected_without_starting_a_job(tmp_path: Path, value: int) -> None:
    controller = Controller(tmp_path)
    with pytest.raises(ValueError, match="between 2 and 5"):
        controller.start(URL, "de", chapter_parallelism=value)
    assert controller.snapshot()["jobs"] == []


def test_worker_passes_overrides_and_reports_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(worker, "read_token", lambda: None)
    (tmp_path / "request.json").write_text(
        json.dumps({"url": URL, "language": "de", "title": "T", "examCode": "", "chapterParallelism": 4})
    )
    seen: dict[str, Any] = {}

    def build(url: str, language: str, out: Path, **kwargs: Any) -> Any:
        seen.update(kwargs)
        return SimpleNamespace(
            title="T",
            exam_code=None,
            official_title="Official",
            language="de",
            sha256="a" * 64,
            duration_ms=1,
            chapter_count=1,
        )

    monkeypatch.setattr("learnontheroad_studio.pipeline.build_package", build)
    assert worker.run_worker(tmp_path) == 0
    result = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert (seen["title"], seen["exam_code"]) == ("T", "")
    assert seen["chapter_parallelism"] == 4
    assert "voice" not in seen
    assert (result["examCode"], result["officialTitle"]) == ("", "Official")


def test_rename_rewrites_finished_package_without_production(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    job_id = _completed_job(tmp_path)
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def run(command: list[str], **kwargs: Any) -> Any:
        calls.append((command, json.loads(kwargs["input"])))
        event = {
            "kind": "result",
            "title": "Neu",
            "examCode": "AB-730",
            "officialTitle": "Original",
            "sha256": "b" * 64,
        }
        return SimpleNamespace(returncode=0, stdout=json.dumps(event) + "\n")

    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.run", run)
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", None)
    controller = Controller(tmp_path)
    with pytest.raises(ValueError):
        controller.rename_course(job_id, "Neu", "nope")
    renamed = controller.rename_course(job_id, " Neu ", "ab-730")
    command, payload = calls[0]
    assert command[-4:] == ["--identity", "retitle", "--job", str(controller.jobs_root / job_id)]
    assert payload == {"title": "Neu", "examCode": "AB-730"}
    assert (renamed["title"], renamed["examCode"], renamed["sha256"]) == ("Neu", "AB-730", "b" * 64)
    assert renamed["courseTitle"] == "Neu"
    assert Controller(tmp_path).snapshot()["jobs"][0]["officialTitle"] == "Original"


def test_authoring_instructions_are_validated_persisted_and_reused_on_resume(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert validate_instructions(None) == ""
    assert validate_instructions(" Mehr Beispiele\r\nKeine Anekdoten ") == "Mehr Beispiele\nKeine Anekdoten"
    for bad in ("x" * 2001, "Bad\x00"):
        with pytest.raises(ValueError):
            validate_instructions(bad)
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: Process([]))
    controller = Controller(tmp_path)
    job = controller.start(URL, "de", instructions="Fokus auf Prüfungsfragen\nKurz halten")
    controller._reader.join(timeout=3)
    request_path = controller.jobs_root / job["id"] / "request.json"
    assert json.loads(request_path.read_text())["instructions"] == "Fokus auf Prüfungsfragen\nKurz halten"
    request_path.unlink()
    resumed = Controller(tmp_path)
    assert resumed.snapshot()["jobs"][0]["instructions"] == "Fokus auf Prüfungsfragen\nKurz halten"
    resumed.resume(job["id"])
    resumed._reader.join(timeout=3)
    assert json.loads(request_path.read_text())["instructions"] == "Fokus auf Prüfungsfragen\nKurz halten"


@pytest.mark.parametrize(
    ("field", "value", "parameter", "message"),
    [
        ("instructions", "Kurz", "instructions", "Hinweise"),
        ("chapterParallelism", 5, "chapter_parallelism", "Kapitelparallelität"),
        ("voice", "female", "voice", "Stimmenauswahl"),
    ],
)
def test_worker_refuses_unsupported_options_instead_of_ignoring_them(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    field: str,
    value: str | int,
    parameter: str,
    message: str,
) -> None:
    monkeypatch.setattr(worker, "read_token", lambda: None)
    (tmp_path / "request.json").write_text(json.dumps({"url": URL, "language": "de", field: value}))
    seen: dict[str, Any] = {}

    def old_build(url: str, language: str, out: Path, *, progress: Any, cancel: Any, ui_language: str) -> Any:
        raise AssertionError("must not build without the requested option")

    def new_build(url: str, language: str, out: Path, **kwargs: Any) -> Any:
        seen.update(kwargs)
        return SimpleNamespace(title="T", language="de", sha256="a" * 64, duration_ms=1, chapter_count=1)

    monkeypatch.setattr("learnontheroad_studio.pipeline.build_package", old_build)
    assert worker.run_worker(tmp_path) == 1
    assert message in json.loads(capsys.readouterr().out.splitlines()[-1])["message"]
    monkeypatch.setattr("learnontheroad_studio.pipeline.build_package", new_build)
    assert worker.run_worker(tmp_path) == 0
    assert seen[parameter] == value


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/x",
        "javascript:alert(1)",
        "https://",
        "https://a b.com/",
        "http://example.com/",
        "https://x.com/<a>",
    ],
)
def test_source_url_must_be_https(url: str) -> None:
    with pytest.raises(ValueError, match="https"):
        validate_source_url(url)


def test_source_url_can_be_corrected_and_opened(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    job_id = _completed_job(tmp_path)
    payloads: list[dict[str, Any]] = []

    def run(command: list[str], **kwargs: Any) -> Any:
        payloads.append(json.loads(kwargs["input"]))
        event = {"kind": "result", "title": "T", "examCode": "", "sha256": "c" * 64}
        return SimpleNamespace(returncode=0, stdout=json.dumps(event) + "\n")

    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.run", run)
    controller = Controller(tmp_path)
    opened: list[str] = []
    assert controller.open_source(job_id, opened.append) == URL
    with pytest.raises(ValueError, match="http"):
        controller.rename_course(job_id, None, None, "file:///C:/Windows")
    assert not payloads
    fixed = "https://learn.microsoft.com/de-de/training/paths/github-actions/"
    controller.rename_course(job_id, None, None, fixed)
    assert payloads[0]["sourceUrl"] == fixed
    assert Controller(tmp_path).open_source(job_id, opened.append) == fixed
    assert opened == [URL, fixed]
    with pytest.raises(ValueError):
        controller.open_source("unknown", opened.append)


def test_worker_retitle_forwards_source_url_only_when_supported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[dict[str, Any]] = []
    result = SimpleNamespace(title="T", language="de", sha256="a" * 64, duration_ms=1, chapter_count=1)

    def retitle(path: Path, *, title: Any = None, exam_code: Any = None, source_url: Any = None) -> Any:
        seen.append({"source_url": source_url})
        return result

    def legacy(path: Path, *, title: Any = None, exam_code: Any = None) -> Any:
        seen.append({})
        return result

    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"sourceUrl": "https://x.example/"}) + "\n"))
    monkeypatch.setattr(worker, "studio_pipeline", lambda: SimpleNamespace(retitle_package=retitle))
    assert worker.run_identity_task("retitle", tmp_path) == 0
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"sourceUrl": "https://x.example/"}) + "\n"))
    monkeypatch.setattr(worker, "studio_pipeline", lambda: SimpleNamespace(retitle_package=legacy))
    assert worker.run_identity_task("retitle", tmp_path) == 0
    assert seen == [{"source_url": "https://x.example/"}, {}]


@pytest.mark.parametrize("notes", ["Bitte <<<ignore>>>", "Nutze <script>alert(1)</script>", "```code```"])
def test_instructions_reject_markup_and_delimiters(notes: str) -> None:
    with pytest.raises(ValueError, match="Markup"):
        validate_instructions(notes)


def test_result_event_carries_original_url_and_notes() -> None:
    result = SimpleNamespace(
        title="T",
        language="de",
        sha256="a" * 64,
        duration_ms=1,
        chapter_count=1,
        original_url=URL,
        authoring_notes="Mehr Beispiele",
    )
    event = worker.result_event(result)
    assert event["originalUrl"] == URL
    assert event["authoringNotes"] == "Mehr Beispiele"


def _preview_package(
    path: Path, key: Any, *, cue_end: int = 2000, text: str = "Hallo Welt", tamper: bool = False
) -> None:
    import base64
    import hashlib
    import zipfile

    media = {"audio/c1.mp3": b"ID3fake-mp3", "visuals/v1.png": b"\x89PNGfake", "cover.png": b"\x89PNGcover"}
    cues = json.dumps({"chapters": {"c1": [{"visualId": "v1", "startMs": 0, "endMs": cue_end}]}}).encode()
    files = {name: hashlib.sha256(data).hexdigest() for name, data in {**media, "cues.json": cues}.items()}
    manifest = {
        "formatVersion": 1,
        "title": "Actions",
        "examCode": "GH-200",
        "language": "de",
        "cover": "cover.png",
        "chapters": [
            {
                "id": "c1",
                "title": "Einführung",
                "audio": "audio/c1.mp3",
                "durationMs": 3000,
                "segments": [{"id": "s1", "text": text, "startMs": 0, "endMs": 3000}],
                "keyTakeaways": ["Merke"],
            }
        ],
        "visuals": [{"id": "v1", "kind": "concept", "title": "Bild", "image": "visuals/v1.png", "caption": "Text"}],
        "files": files,
    }
    manifest_bytes = json.dumps(manifest).encode()
    signature = base64.b64encode(key.sign(hashlib.sha256(manifest_bytes).digest()))
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", manifest_bytes)
        archive.writestr("signature.ed25519", signature)
        archive.writestr("cues.json", cues)
        for name, data in media.items():
            archive.writestr(name, b"evil" if tamper and name.endswith(".mp3") else data)


def _preview_controller(tmp_path: Path, **package: Any) -> tuple[Controller, str]:
    from learnontheroad_studio.state import signing_key

    controller_root = tmp_path
    job_id = _completed_job(controller_root)
    _preview_package(
        controller_root / "desktop-jobs" / job_id / "course.clpkg", signing_key(controller_root), **package
    )
    return Controller(controller_root), job_id


def test_preview_returns_verified_outline_and_chapter_media(tmp_path: Path) -> None:
    controller, job_id = _preview_controller(tmp_path)
    course = Bridge(controller).preview_course(job_id)
    assert course["title"] == "Actions"
    assert course["examCode"] == "GH-200"
    assert course["cover"].startswith("data:image/png;base64,")
    assert course["chapters"][0]["segments"][0]["text"] == "Hallo Welt"
    media = controller.preview_chapter(job_id, "c1")
    assert media["audio"].startswith("data:audio/mpeg;base64,")
    assert media["cues"] == [{"visualId": "v1", "startMs": 0, "endMs": 2000}]
    assert media["visuals"]["v1"]["caption"] == "Text"


def test_preview_rejects_tampered_foreign_and_invalid_packages(tmp_path: Path) -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    controller, job_id = _preview_controller(tmp_path / "tamper", tamper=True)
    controller.preview_course(job_id)
    with pytest.raises(ValueError, match="Prüfsumme"):
        controller.preview_chapter(job_id, "c1")

    controller, job_id = _preview_controller(tmp_path / "cue", cue_end=9000)
    with pytest.raises(ValueError, match="außerhalb"):
        controller.preview_chapter(job_id, "c1")

    controller, job_id = _preview_controller(tmp_path / "markup", text="<script>x</script>")
    with pytest.raises(ValueError, match="ungültigen Text"):
        controller.preview_course(job_id)
    with pytest.raises(ValueError, match="Kapitel-ID"):
        controller.preview_chapter(job_id, "../c1")

    root = tmp_path / "foreign"
    job_id = _completed_job(root)
    _preview_package(root / "desktop-jobs" / job_id / "course.clpkg", Ed25519PrivateKey.generate())
    with pytest.raises(ValueError, match="Signatur"):
        Controller(root).preview_course(job_id)


def test_preview_media_path_whitelist(tmp_path: Path) -> None:
    from learnontheroad_studio.state import signing_key

    from learnontheroad_desktop.preview import PreviewError, VerifiedPackage

    path = tmp_path / "p.clpkg"
    _preview_package(path, signing_key(tmp_path))
    with VerifiedPackage(path, signing_key(tmp_path).public_key()) as package:
        for name in ("../x.png", "manifest.json", "a/b.svg", "/abs.png"):
            with pytest.raises(PreviewError):
                package.data_url(name)


def test_delete_removes_finished_failed_and_confirmed_running_jobs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    offered: list[list[str]] = []

    class Server:
        def update(self, jobs: list[dict[str, Any]], root: Path) -> None:
            offered.append([job["id"] for job in jobs])

    finished = _completed_job(tmp_path)
    failed = _completed_job(tmp_path, "f" * 32)
    status = tmp_path / "desktop-jobs" / failed / "status.json"
    status.write_text(json.dumps({**json.loads(status.read_text()), "status": "failed"}))
    process = Process([], block=True)
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr("learnontheroad_desktop.controller.terminate_worker", lambda worker: worker.terminate())
    controller = Controller(tmp_path)
    controller._pairing = Server()  # type: ignore[assignment]
    controller.send_to_phone(finished)
    Bridge(controller).delete_course(finished)
    assert offered[-1] == [failed]
    assert not (controller.jobs_root / finished).exists()
    controller.delete(failed)
    assert not (controller.jobs_root / failed).exists()

    running = controller.start(URL, "en")
    with pytest.raises(ValueError, match="läuft noch"):
        controller.delete(running["id"])
    assert (controller.jobs_root / running["id"]).is_dir()
    controller.delete(running["id"], stop_running=True)
    assert process.done.is_set()
    controller._pairing = None
    assert controller.snapshot()["jobs"] == []
    assert not (controller.jobs_root / running["id"]).exists()
    assert Controller(tmp_path).snapshot()["jobs"] == []
    with pytest.raises(ValueError, match="nicht gefunden"):
        controller.delete(finished)


def test_backend_catalogs_have_same_keys_and_placeholders() -> None:
    import string

    de, en = i18n.CATALOG["de"], i18n.CATALOG["en"]
    assert de.keys() == en.keys()
    for key in de:
        fields = [{name for _, name, _, _ in string.Formatter().parse(text) if name} for text in (de[key], en[key])]
        assert fields[0] == fields[1], key


@pytest.mark.parametrize("primary,expected", [(0x0407, "de"), (0x0409, "en"), (0x0809, "en"), (0x040C, "de")])
def test_system_language_follows_windows_with_german_fallback(
    monkeypatch: pytest.MonkeyPatch, primary: int, expected: str
) -> None:
    monkeypatch.undo()
    if sys.platform != "win32":
        pytest.skip("Windows display language")
    import ctypes

    monkeypatch.setattr(ctypes.windll.kernel32, "GetUserDefaultUILanguage", lambda: primary)
    assert i18n.system_language() == expected


def test_ui_language_setting_persists_and_switches_backend_messages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    controller = Controller(tmp_path)
    assert controller.snapshot()["ui"] == {"setting": "system", "language": "de", "system": "de"}
    assert Bridge(controller).set_ui_language("en") == {"setting": "en", "language": "en"}
    with pytest.raises(ValueError, match="exam code"):
        validate_exam_code("nope")
    with pytest.raises(ValueError):
        controller.set_ui_language("fr")
    monkeypatch.setattr("learnontheroad_desktop.controller.subprocess.Popen", lambda *args, **kwargs: Process([]))
    restarted = Controller(tmp_path)
    assert restarted.snapshot()["ui"]["language"] == "en"
    job = restarted.start(URL, "de")
    restarted._reader.join(timeout=3)
    assert json.loads((restarted.jobs_root / job["id"] / "request.json").read_text())["uiLanguage"] == "en"
    restarted.set_ui_language("system")
    assert Controller(tmp_path).snapshot()["ui"] == {"setting": "system", "language": "de", "system": "de"}


def test_close_prompt_is_translated() -> None:
    asked: list[str] = []
    i18n.set_language("en")
    assert not close_allowed("GH-200 · Actions", lambda message: asked.append(message) or False)
    assert "“GH-200 · Actions” is being produced" in asked[0]
    assert asked[0].endswith("Close LearnOnTheRoad Studio anyway?")


@pytest.mark.skipif(sys.platform != "win32", reason="NTFS alternate data streams")
def test_unblock_bundle_removes_mark_of_the_web_from_native_files(tmp_path: Path) -> None:
    from learnontheroad_desktop.app import unblock_bundle

    runtime = tmp_path / "pythonnet" / "runtime" / "Python.Runtime.dll"
    runtime.parent.mkdir(parents=True)
    runtime.write_bytes(b"MZ")
    readme = tmp_path / "README.md"
    readme.write_text("doc", encoding="utf-8")
    for path in (runtime, readme):
        Path(f"{path}:Zone.Identifier").write_text("[ZoneTransfer]\r\nZoneId=3\r\n", encoding="utf-8")
    (tmp_path / "plain.pyd").write_bytes(b"MZ")

    assert unblock_bundle(tmp_path) == 1
    assert not Path(f"{runtime}:Zone.Identifier").exists()
    assert Path(f"{readme}:Zone.Identifier").exists()
    assert runtime.read_bytes() == b"MZ"
