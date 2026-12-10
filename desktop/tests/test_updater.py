import ctypes
import hashlib
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from learnontheroad_desktop import i18n, runtime, updater
from learnontheroad_desktop.controller import Controller
from learnontheroad_desktop.runtime import ASSEMBLIES, bundled_interop, validate_bundle

PAYLOAD = b"nupkg-1.1.0"
DIGEST = hashlib.sha256(PAYLOAD).hexdigest()


def asset(version: str = "1.1.0", architecture: str = "x64", **changes: Any) -> SimpleNamespace:
    values = {
        "PackageId": updater.PACK_ID,
        "Version": version,
        "Type": "Full",
        "FileName": updater.package_name(version, architecture),
        "SHA256": DIGEST,
        **changes,
    }
    return SimpleNamespace(**values)


class FakeManager:
    def __init__(self, target: Any = None, packages: Path | None = None, payload: bytes = PAYLOAD) -> None:
        self.target = target
        self.packages = packages
        self.payload = payload
        self.applied: list[tuple[Any, bool, bool]] = []
        self.fail_apply = False

    def check_for_updates(self) -> Any:
        return None if self.target is None else SimpleNamespace(TargetFullRelease=self.target)

    def download_updates(self, info: Any, progress: Any) -> None:
        for value in (-5, 40, 100, 150):
            progress(value)
        assert self.packages is not None
        self.packages.mkdir(parents=True, exist_ok=True)
        (self.packages / info.TargetFullRelease.FileName).write_bytes(self.payload)

    def wait_exit_then_apply_updates(self, info: Any, silent: bool = False, restart: bool = True) -> None:
        if self.fail_apply:
            raise OSError("Update.exe missing")
        self.applied.append((info, silent, restart))


def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str = "1.0.0") -> Path:
    """Velopack layout: <root>/current/<app> with downloads in <root>/packages."""
    current = tmp_path / "root" / "current"
    current.mkdir(parents=True)
    (current / updater.EXE).write_text("exe")
    (current / updater.INVENTORY).write_text(json.dumps({"version": version, "architecture": "x64"}))
    monkeypatch.setattr(updater, "installation", lambda: current)
    monkeypatch.setattr(updater, "installed_version", lambda root=None: version)
    monkeypatch.setattr(updater, "installed_architecture", lambda root=None: "x64")
    monkeypatch.setattr(updater, "authenticode", lambda _path: ("NotSigned", ""))
    return current


def sums_client(monkeypatch: pytest.MonkeyPatch, text: str, status: int = 200) -> list[str]:
    requested: list[str] = []
    real_client = httpx.Client

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(status, text=text)

    monkeypatch.setattr(updater.httpx, "Client", lambda **_: real_client(transport=httpx.MockTransport(handler)))
    return requested


def ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **kwargs: Any) -> tuple[updater.Updater, FakeManager]:
    current = installed(tmp_path, monkeypatch)
    manager = FakeManager(asset(), current.parent / "packages", **kwargs)
    machine = updater.Updater(tmp_path / "data", manager=manager, migrate=False)
    machine.check()
    return machine, manager


@pytest.mark.parametrize(
    "current,available,newer",
    [
        ("1.0.0", "1.0.1", True),
        ("1.0.0", "1.0.0", False),
        ("1.1.0", "1.0.0", False),
        ("1.0.0-beta.2", "1.0.0", True),
        ("1.9.0", "1.10.0", True),
    ],
)
def test_release_versions(current: str, available: str, newer: bool) -> None:
    assert (updater.target_version(asset(available), current, "x64") is not None) == newer


@pytest.mark.parametrize(
    "changes",
    [
        {"Version": "2.0.0-beta.1"},
        {"Version": None},
        {"Version": "latest"},
        {"PackageId": "Other"},
        {"Type": "Delta"},
        {"FileName": "../evil.nupkg"},
        {"FileName": updater.package_name("1.1.0", "arm64")},
        {"SHA256": "abc"},
    ],
)
def test_malformed_or_foreign_assets_are_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        updater.target_version(asset(**changes), "1.0.0", "x64")


def test_architecture_channels_never_cross() -> None:
    assert updater.channel("x64") == "win-x64"
    assert updater.package_name("1.2.3", "arm64") == "LearnOnTheRoadStudio-1.2.3-win-arm64-full.nupkg"
    assert updater.setup_name("1.2.3", "arm64") == "LearnOnTheRoad-Studio-Setup-1.2.3-windows-arm64.exe"
    assert updater.target_version(asset(architecture="arm64"), "1.0.0", "arm64") == "1.1.0"
    with pytest.raises(ValueError):
        updater.target_version(asset(architecture="x64"), "1.0.0", "arm64")
    with pytest.raises(ValueError):
        updater.channel("x86")


@pytest.mark.parametrize("value", [None, {}, {"Assets": "x"}, {"Assets": []}, {"Assets": [{"Type": "Delta"}]}])
def test_malformed_feed(value: object) -> None:
    with pytest.raises(ValueError):
        updater.feed_latest(value, "1.0.0", "x64")


def test_feed_picks_newest_full_release() -> None:
    feed = {"Assets": [vars(asset("1.1.0")), vars(asset("1.2.0")), {**vars(asset("1.3.0")), "Type": "Delta"}]}
    latest = updater.feed_latest(feed, "1.0.0", "x64")
    assert latest is not None and latest.Version == "1.2.0"
    assert updater.feed_latest(feed, "1.2.0", "x64") is None


def test_source_mode_checks_public_feed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installed(tmp_path, monkeypatch)
    monkeypatch.setattr(updater, "velopack_manager", lambda: None)
    feed = json.dumps({"Assets": [vars(asset("1.2.0"))]})
    requested = sums_client(monkeypatch, feed)
    machine = updater.Updater(tmp_path / "data")
    assert not machine.snapshot()["supported"]
    machine.check()
    assert machine.snapshot()["state"] == "available"
    assert machine.snapshot()["available"] == "1.2.0"
    assert requested == [f"{updater.FEED}/releases.win-x64.json"]
    with pytest.raises(RuntimeError):
        machine.begin(download=True)


@pytest.mark.parametrize("status", [404, 503])
def test_unavailable_feed_has_error_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    installed(tmp_path, monkeypatch)
    monkeypatch.setattr(updater, "velopack_manager", lambda: None)
    sums_client(monkeypatch, "", status)
    machine = updater.Updater(tmp_path / "data")
    machine._work(False)
    assert machine.snapshot()["state"] == "error"


def test_check_newer_equal_and_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installed(tmp_path, monkeypatch)
    manager = FakeManager(asset("1.0.0"))
    machine = updater.Updater(tmp_path / "data", manager=manager, migrate=False)
    assert machine.snapshot()["supported"]
    machine.check()
    assert machine.snapshot()["state"] == "current"
    manager.target = None
    machine.check()
    assert machine.snapshot()["state"] == "current"
    manager.target = asset("1.1.0")
    machine.check()
    assert machine.snapshot()["state"] == "available"
    assert machine.snapshot()["available"] == "1.1.0"


def test_download_verifies_published_checksum(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    machine, manager = ready(tmp_path, monkeypatch)
    name = updater.package_name("1.1.0", "x64")
    requested = sums_client(monkeypatch, f"{'0' * 64}  other.exe\n{DIGEST}  {name}\n")
    machine.download()
    assert machine.snapshot()["state"] == "ready"
    assert machine.snapshot()["progress"] == 100
    assert requested == [f"https://github.com/{updater.REPO}/releases/download/v1.1.0/SHA256SUMS.txt"]


@pytest.mark.parametrize(
    "sums,payload",
    [
        ("", PAYLOAD),  # entry missing
        (f"{'0' * 64}  {updater.package_name('1.1.0', 'x64')}\n", PAYLOAD),  # SHA256SUMS disagrees
        (f"{DIGEST}  {updater.package_name('1.1.0', 'x64')}\n", b"tampered"),  # package differs
    ],
)
def test_checksum_failures_do_not_become_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sums: str, payload: bytes
) -> None:
    machine, manager = ready(tmp_path, monkeypatch, payload=payload)
    sums_client(monkeypatch, sums)
    with pytest.raises(ValueError):
        machine.download()
    assert machine.snapshot()["state"] != "ready"
    with pytest.raises(RuntimeError):
        machine.launch()
    assert not manager.applied


def test_download_failure_reports_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    machine, manager = ready(tmp_path, monkeypatch)
    sums_client(monkeypatch, "", 503)
    machine._work(True)
    assert machine.snapshot()["state"] == "error"
    assert "503" in machine.snapshot()["message"]


def test_feed_checksum_must_match_sums(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    current = installed(tmp_path, monkeypatch)
    manager = FakeManager(asset(SHA256="1" * 64), current.parent / "packages")
    machine = updater.Updater(tmp_path / "data", manager=manager, migrate=False)
    machine.check()
    sums_client(monkeypatch, f"{DIGEST}  {updater.package_name('1.1.0', 'x64')}\n")
    with pytest.raises(ValueError):
        machine.download()


def test_progress_is_clamped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    machine, _ = ready(tmp_path, monkeypatch)
    seen: list[int] = []
    original = machine._set

    def record(**values: Any) -> None:
        if "progress" in values:
            seen.append(values["progress"])
        original(**values)

    monkeypatch.setattr(machine, "_set", record)
    sums_client(monkeypatch, f"{DIGEST}  {updater.package_name('1.1.0', 'x64')}\n")
    machine.download()
    assert seen == [0, 40, 99, 99, 100]


def package(path: Path, exe: bytes = b"MZ") -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"lib/app/{updater.EXE}", exe)
    return path


@pytest.mark.parametrize(
    "installed_sig,package_sig,accepted",
    [
        (("NotSigned", ""), ("NotSigned", ""), True),
        (("Valid", "CN=LearnOnTheRoad"), ("Valid", "CN=LearnOnTheRoad"), True),
        (("Valid", "CN=LearnOnTheRoad"), ("NotSigned", ""), False),
        (("Valid", "CN=LearnOnTheRoad"), ("HashMismatch", "CN=LearnOnTheRoad"), False),
        (("Valid", "CN=LearnOnTheRoad"), ("Valid", "CN=Someone else"), False),
    ],
)
def test_signed_installation_requires_same_publisher(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    installed_sig: tuple[str, str],
    package_sig: tuple[str, str],
    accepted: bool,
) -> None:
    exe = tmp_path / "installed.exe"
    monkeypatch.setattr(updater, "authenticode", lambda path: installed_sig if path == exe else package_sig)
    nupkg = package(tmp_path / "p.nupkg")
    if accepted:
        updater.verify_signature(nupkg, exe)
    else:
        with pytest.raises(ValueError):
            updater.verify_signature(nupkg, exe)


def test_signed_installation_rejects_package_without_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(updater, "authenticode", lambda _path: ("Valid", "CN=A"))
    broken = tmp_path / "broken.nupkg"
    broken.write_bytes(b"not a zip")
    with pytest.raises(ValueError):
        updater.verify_signature(broken, tmp_path / "installed.exe")


def test_launch_hands_over_to_velopack_and_records_pending(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    machine, manager = ready(tmp_path, monkeypatch)
    with pytest.raises(RuntimeError):
        machine.launch()
    sums_client(monkeypatch, f"{DIGEST}  {updater.package_name('1.1.0', 'x64')}\n")
    machine.download()
    machine.launch()
    assert manager.applied and manager.applied[0][1:] == (False, True)
    assert machine.snapshot()["state"] == "restarting"
    assert json.loads((tmp_path / "data" / updater.PENDING).read_text()) == {"version": "1.1.0"}


def test_launch_failure_keeps_running_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    machine, manager = ready(tmp_path, monkeypatch)
    sums_client(monkeypatch, f"{DIGEST}  {updater.package_name('1.1.0', 'x64')}\n")
    machine.download()
    manager.fail_apply = True
    with pytest.raises(OSError):
        machine.launch()
    assert not (tmp_path / "data" / updater.PENDING).exists()
    assert machine.snapshot()["state"] == "ready"


@pytest.mark.parametrize("version,state", [("1.1.0", "installed"), ("1.2.0", "error")])
def test_pending_result_after_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str, state: str
) -> None:
    installed(tmp_path, monkeypatch, "1.1.0")
    data = tmp_path / "data"
    data.mkdir()
    (data / updater.PENDING).write_text(json.dumps({"version": version}))
    machine = updater.Updater(data, manager=FakeManager(), migrate=False)
    assert machine.snapshot()["state"] == state
    assert not (data / updater.PENDING).exists()


def test_busy_states_reject_second_operation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    machine, _ = ready(tmp_path, monkeypatch)
    machine._set(state="downloading")
    with pytest.raises(RuntimeError):
        machine.begin()


def legacy(tmp_path: Path) -> tuple[Path, Path, Path]:
    location = tmp_path / "Programs" / "LearnOnTheRoad Studio"
    location.mkdir(parents=True)
    (location / "unins000.exe").write_text("uninstaller")
    programs = tmp_path / "StartMenu"
    programs.mkdir()
    (programs / updater.SHORTCUT).write_bytes(b"velopack shortcut")
    data = tmp_path / "CarLearnStudio"
    data.mkdir()
    (data / "settings.json").write_text("{}")
    return location, programs, data


def test_legacy_inno_copy_is_removed_and_shortcut_restored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(updater.time, "sleep", lambda _s: None)
    location, programs, data = legacy(tmp_path)
    calls: list[list[str]] = []

    def uninstall(command: list[str], **_kwargs: Any) -> SimpleNamespace:
        calls.append(command)
        (location / "unins000.exe").unlink()
        (programs / updater.SHORTCUT).unlink()  # Inno removes its identically named shortcut.
        return SimpleNamespace(returncode=0)

    assert updater.remove_legacy(location, programs, run=uninstall, running=lambda _p: False)
    assert calls[0][1:] == ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    assert (programs / updater.SHORTCUT).read_bytes() == b"velopack shortcut"
    assert (data / "settings.json").read_text() == "{}"


def test_running_legacy_copy_is_left_alone(tmp_path: Path) -> None:
    location, programs, _ = legacy(tmp_path)
    assert not updater.remove_legacy(
        location, programs, run=lambda *_a, **_k: pytest.fail("must not uninstall"), running=lambda _p: True
    )
    assert (location / "unins000.exe").exists()


def test_failed_legacy_uninstall_restores_shortcut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(updater.time, "sleep", lambda _s: None)
    location, programs, _ = legacy(tmp_path)

    def broken(*_args: Any, **_kwargs: Any) -> None:
        (programs / updater.SHORTCUT).unlink()
        raise OSError("blocked")

    with pytest.raises(OSError):
        updater.remove_legacy(location, programs, run=broken, running=lambda _p: False)
    assert (programs / updater.SHORTCUT).exists()
    monkeypatch.setattr(updater, "legacy_installation", lambda: location)
    monkeypatch.setattr(updater, "remove_legacy", lambda *_a: (_ for _ in ()).throw(OSError("x")))
    assert updater.migrate_legacy() is False


def test_unpacked_or_source_runs_have_no_velopack_manager(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert updater.velopack_manager() is None


@pytest.mark.parametrize("version", ["", "latest", "1.0", "v1.2.3.exe", "1.2.3\n"])
def test_invalid_versions(version: str) -> None:
    with pytest.raises(ValueError):
        updater.version_key(version)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Authenticode")
def test_authenticode_reports_unsigned_file(tmp_path: Path) -> None:
    unsigned = tmp_path / "unsigned path's & file.exe"
    unsigned.write_bytes(b"MZ not signed")
    status, subject = updater.authenticode(unsigned)
    assert status != "Valid"
    assert subject == ""


def test_active_production_cannot_install_or_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    controller = Controller(tmp_path)
    controller._jobs["active"] = {"status": "running", "title": "course"}
    monkeypatch.setattr(controller.updater, "launch", lambda: pytest.fail("must not launch"))
    controller.request_exit = lambda: pytest.fail("must not exit")
    with pytest.raises(RuntimeError):
        controller.install_update()
    assert not controller._closing
    assert controller._jobs["active"]["status"] == "running"


def test_runtime_proper_missing_and_incompatible(tmp_path: Path) -> None:
    i18n.set_language("en")
    files = [
        "python312.dll",
        "pythonnet/runtime/Python.Runtime.dll",
        *("webview/lib/" + name for name in ASSEMBLIES),
        "webview/lib/runtimes/win-x64/native/WebView2Loader.dll",
    ]
    for name in files:
        path = tmp_path.joinpath(*name.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"bundled")
    validate_bundle(tmp_path)
    assert bundled_interop(tmp_path, ASSEMBLIES[0]) == tmp_path / "webview" / "lib" / ASSEMBLIES[0]
    with pytest.raises(RuntimeError, match="incompatible"):
        validate_bundle(tmp_path, python=(3, 11))
    with pytest.raises(RuntimeError, match="incompatible"):
        validate_bundle(tmp_path, bits=32)
    for name in files:
        path = tmp_path.joinpath(*name.split("/"))
        path.unlink()
        with pytest.raises(RuntimeError, match="Installation file missing"):
            validate_bundle(tmp_path)
        path.write_bytes(b"bundled")
    i18n.set_language("de")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows prerequisite probe")
@pytest.mark.parametrize("available", [False, True])
def test_evergreen_probe_missing_and_proper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    available: bool,
) -> None:
    import webview.util

    i18n.set_language("en")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(runtime, "validate_bundle", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(runtime, "_install_netfx_host", lambda _bridge: None)
    monkeypatch.setattr(runtime, "bundled_interop", lambda root, name: root / name)
    monkeypatch.setattr(webview.util, "interop_dll_path", webview.util.interop_dll_path)

    def probe(_folder: object, pointer: object) -> int:
        if available:
            pointer.contents.value = 123  # type: ignore[attr-defined]
        return 0 if available else -1

    callback = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_void_p))(probe)
    monkeypatch.setattr(
        ctypes,
        "WinDLL",
        lambda _: SimpleNamespace(
            GetAvailableCoreWebView2BrowserVersionString=callback,
        ),
    )
    released = []

    class Free:
        argtypes = []

        def __call__(self, value: object) -> None:
            released.append(value)

    monkeypatch.setattr(ctypes.windll.ole32, "CoTaskMemFree", Free())
    if available:
        runtime.configure_windows_runtime()
        assert released
    else:
        with pytest.raises(RuntimeError, match="Evergreen Runtime is missing"):
            runtime.configure_windows_runtime()
    i18n.set_language("de")


def test_installed_architecture_follows_manifest_not_os(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # An x64 Studio emulated on ARM64 Windows keeps receiving x64 updates.
    monkeypatch.setattr(runtime.platform, "machine", lambda: "ARM64")
    (tmp_path / updater.INVENTORY).write_text(json.dumps({"version": "1.0.0", "files": [updater.EXE]}))
    assert updater.installed_architecture(tmp_path) == "x64"
    (tmp_path / updater.INVENTORY).write_text(
        json.dumps({"version": "1.0.0", "architecture": "arm64", "files": [updater.EXE]})
    )
    assert updater.installed_architecture(tmp_path) == "arm64"
    (tmp_path / updater.INVENTORY).write_text(json.dumps({"version": "1.0.0", "architecture": "x86", "files": []}))
    with pytest.raises(ValueError):
        updater.installed_architecture(tmp_path)
    (tmp_path / updater.INVENTORY).unlink()
    assert updater.installed_architecture(tmp_path) == "arm64"


@pytest.mark.parametrize(
    "machine,expected", [("AMD64", "x64"), ("x86_64", "x64"), ("ARM64", "arm64"), ("aarch64", "arm64")]
)
def test_architecture_names(machine: str, expected: str) -> None:
    assert runtime.architecture_name(machine) == expected


def test_unsupported_process_architecture_is_actionable() -> None:
    i18n.set_language("en")
    with pytest.raises(RuntimeError, match="windows-arm64.exe"):
        runtime.architecture_name("x86")
    i18n.set_language("de")


@pytest.mark.parametrize(
    "architecture,native,build,ok",
    [
        ("x64", "x64", 14393, True),
        ("x64", "arm64", 22631, True),
        ("arm64", "arm64", 22000, True),
        ("arm64", "arm64", 19045, False),
        ("arm64", "x64", 26100, False),
        ("x64", "x86", 19045, False),
        ("x64", "x64", 9600, False),
        ("x86", "x64", 26100, False),
    ],
)
def test_windows_architecture_requirements(architecture: str, native: str, build: int, ok: bool) -> None:
    i18n.set_language("en")
    if ok:
        assert runtime.check_windows(architecture, native, build) is runtime.REQUIREMENTS[architecture]
    else:
        with pytest.raises(RuntimeError, match="Use the setup for this PC"):
            runtime.check_windows(architecture, native, build)
    i18n.set_language("de")


def test_arm64_bundle_requires_native_loader_and_netfx_bridge(tmp_path: Path) -> None:
    i18n.set_language("en")
    files = [
        "python312.dll",
        "pythonnet/runtime/Python.Runtime.dll",
        *("webview/lib/" + name for name in ASSEMBLIES),
        "webview/lib/runtimes/win-arm64/native/WebView2Loader.dll",
        runtime.NETFX_BRIDGE,
    ]
    for name in files:
        path = tmp_path.joinpath(*name.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"bundled")
    validate_bundle(tmp_path, architecture="arm64")
    with pytest.raises(RuntimeError, match="WebView2Loader.dll"):
        validate_bundle(tmp_path, architecture="x64")
    for name in files[-2:]:
        path = tmp_path.joinpath(*name.split("/"))
        path.unlink()
        with pytest.raises(RuntimeError, match="Installation file missing"):
            validate_bundle(tmp_path, architecture="arm64")
        path.write_bytes(b"bundled")
    with pytest.raises(RuntimeError, match="Windows-x86 setup"):
        validate_bundle(tmp_path, architecture="x86")
    i18n.set_language("de")
