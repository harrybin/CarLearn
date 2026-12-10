import ctypes
import hashlib
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from learnontheroad_desktop import i18n, runtime, updater
from learnontheroad_desktop.controller import Controller
from learnontheroad_desktop.runtime import ASSEMBLIES, bundled_interop, validate_bundle


def release(version: str = "1.2.3") -> dict:
    tag = "v" + version
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "assets": [
            {"name": name, "browser_download_url": f"https://github.com/{updater.REPO}/releases/download/{tag}/{name}"}
            for name in (updater.ASSET, "SHA256SUMS.txt")
        ],
    }


def bundle(root: Path, version: str, *, extra: bool = False) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "_internal").mkdir(exist_ok=True)
    (root / updater.EXE).write_text("exe-" + version)
    (root / (updater.EXE + ".config")).write_text("config")
    (root / "_internal" / "runtime.dll").write_text("runtime-" + version)
    files = [updater.EXE, updater.EXE + ".config", "_internal/runtime.dll"]
    if extra:
        (root / "README.md").write_text("new documentation")
        files.append("README.md")
    updater.write_json(root / updater.INVENTORY, {"version": version, "files": files})


def plan(tmp_path: Path) -> tuple[Path, Path, Path]:
    target, stage = tmp_path / "installed", tmp_path / "stage"
    bundle(target, "1.0.0")
    bundle(stage, "1.1.0", extra=True)
    path = tmp_path / "plan.json"
    updater.write_json(
        path,
        {
            "target": str(target),
            "stage": str(stage),
            "setup": str(tmp_path / updater.ASSET),
            "data": str(tmp_path / "data"),
            "pid": 2147483647,
            "created": 0,
        },
    )
    return path, target, stage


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
    assert (updater.release_info(release(available), current) is not None) == newer


@pytest.mark.parametrize("value", [None, {}, {"draft": True}, "not-json"])
def test_malformed_release(value: object) -> None:
    with pytest.raises(ValueError):
        updater.release_info(value, "1.0.0")


def test_untrusted_assets_and_prereleases_are_rejected() -> None:
    data = release()
    data["assets"][0]["browser_download_url"] = "https://example.com/setup.exe"
    with pytest.raises(ValueError):
        updater.release_info(data, "1.0.0")
    with pytest.raises(ValueError):
        updater.release_info(release("2.0.0-beta.1"), "1.0.0")
    data = release()
    data["assets"].append(data["assets"][0])
    with pytest.raises(ValueError):
        updater.release_info(data, "1.0.0")


@pytest.mark.parametrize("version", ["", "latest", "1.0", "v1.2.3.exe", "1.2.3\n"])
def test_invalid_versions(version: str) -> None:
    with pytest.raises(ValueError):
        updater.version_key(version)


def test_checksum_manifest_exact_unique_match() -> None:
    digest = "a" * 64
    assert updater.checksum(f"{digest}  {updater.ASSET}\n") == digest
    for text in (f"{digest}  another.exe", f"{digest}  {updater.ASSET}\n" * 2, "invalid"):
        with pytest.raises(ValueError):
            updater.checksum(text)


@pytest.mark.parametrize(
    "name",
    [
        "../evil",
        "_internal/../evil",
        "_internal\\evil",
        "C:/evil",
        "_internal/NUL.dll",
        "_internal/file.dll:ads",
        "_internal/trailing.",
        "_internal//file",
        "settings.json",
    ],
)
def test_unsafe_owned_paths(name: str) -> None:
    with pytest.raises(ValueError):
        updater.safe_name(name)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows short path aliases")
def test_windows_short_path_alias_is_not_a_symlink(tmp_path: Path) -> None:
    (tmp_path / updater.EXE).write_text("runtime")
    short = ctypes.create_unicode_buffer(32768)
    result = ctypes.windll.kernel32.GetShortPathNameW(str(tmp_path), short, len(short))
    assert result > 0
    assert updater.checked_target(Path(short.value), updater.EXE) == (tmp_path / updater.EXE).resolve()


def test_stage_validation_and_unrelated_file_collision(tmp_path: Path) -> None:
    path, target, stage = plan(tmp_path)
    updater.validate_stage(stage, "1.1.0")
    (target / "README.md").write_text("user notes")
    with pytest.raises(ValueError):
        updater.apply_transaction(path, lambda _: None)
    assert (target / "README.md").read_text() == "user notes"
    (stage / "_internal" / "unexpected.dll").write_text("extra")
    with pytest.raises(ValueError):
        updater.validate_stage(stage, "1.1.0")


def test_install_preserves_data_and_removes_obsolete_owned_files(tmp_path: Path) -> None:
    path, target, _ = plan(tmp_path)
    old_manifest = json.loads((target / updater.INVENTORY).read_text())
    (target / "_internal" / "obsolete.dll").write_text("obsolete runtime")
    old_manifest["files"].append("_internal/obsolete.dll")
    updater.write_json(target / updater.INVENTORY, old_manifest)
    user = target / "user-data"
    user.mkdir()
    for name in ("settings.json", "course.clpkg", "resume.json"):
        (user / name).write_text("keep")
    (target / "notes.txt").write_text("unrelated")
    (target / "unins000.dat").write_text("uninstall")
    updater.apply_transaction(path, lambda _: None)
    assert (target / updater.EXE).read_text() == "exe-1.1.0"
    assert (target / "notes.txt").read_text() == "unrelated"
    assert (target / "unins000.dat").read_text() == "uninstall"
    assert not (target / "_internal" / "obsolete.dll").exists()
    assert all((user / name).read_text() == "keep" for name in ("settings.json", "course.clpkg", "resume.json"))
    assert not (tmp_path / "journal.json").exists()


def test_legacy_unknown_runtime_files_are_preserved(tmp_path: Path) -> None:
    path, target, _ = plan(tmp_path)
    (target / updater.INVENTORY).unlink()
    (target / "_internal" / "user-notes.txt").write_text("keep")
    updater.apply_transaction(path, lambda _: None)
    assert (target / "_internal" / "user-notes.txt").read_text() == "keep"


def test_transient_windows_lock_is_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = Path.replace
    source, destination = tmp_path / "source", tmp_path / "destination"
    source.write_text("new runtime")
    destination.write_text("old runtime")
    attempts = 0

    def locked(path: Path, target: Path) -> Path:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise PermissionError("brief scanner lock")
        return original(path, target)

    monkeypatch.setattr(Path, "replace", locked)
    monkeypatch.setattr(updater.time, "sleep", lambda _: None)
    updater.replace_file(source, destination)
    assert attempts == 2
    assert destination.read_text() == "new runtime"


@pytest.mark.parametrize("failure", ["health", "setup"])
def test_install_failure_rolls_back(tmp_path: Path, failure: str) -> None:
    path, target, stage = plan(tmp_path)
    before = {p.relative_to(target): p.read_bytes() for p in target.rglob("*") if p.is_file()}

    def fail(_: Path) -> None:
        raise RuntimeError("startup failed")

    def partial_install(_: Path, destination: Path) -> None:
        updater.replace_file(stage / updater.EXE, destination / updater.EXE)
        (destination / "unins000.dat").write_text("partial uninstall")
        raise RuntimeError("setup failed")

    with pytest.raises(RuntimeError):
        updater.apply_transaction(
            path,
            fail if failure == "health" else lambda _: None,
            partial_install if failure == "setup" else None,
        )
    assert {p.relative_to(target): p.read_bytes() for p in target.rglob("*") if p.is_file()} == before
    assert not (tmp_path / "journal.json").exists()


def test_journal_recovers_interrupted_update(tmp_path: Path) -> None:
    path, target, _ = plan(tmp_path)
    backup = tmp_path / "backup"
    backup.mkdir()
    (backup / updater.EXE).write_text("original")
    (target / updater.EXE).write_text("partial")
    updater.write_json(tmp_path / "journal.json", {"existing": [updater.EXE], "new": ["README.md"]})
    (target / "README.md").write_text("partial")
    with pytest.raises(RuntimeError):
        updater.apply_transaction(path, lambda _: None)
    assert (target / updater.EXE).read_text() == "original"
    assert not (target / "README.md").exists()


def test_download_verified_before_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installed = tmp_path / "current"
    bundle(installed, "1.0.0")
    monkeypatch.setattr(updater, "installation", lambda: installed)
    machine = updater.Updater(tmp_path / "data")
    machine._release = updater.release_info(release("1.1.0"), "1.0.0")
    payload = b"verified-setup"
    digest = hashlib.sha256(payload).hexdigest()
    calls: list[Path] = []

    def setup(executable: Path, target: Path, *, staging: bool = False) -> None:
        assert staging
        assert executable.read_bytes() == payload
        calls.append(target)
        bundle(target, "1.1.0")

    monkeypatch.setattr(updater, "run_setup", setup)
    for valid in (False, True):
        transport = httpx.MockTransport(
            lambda request, valid=valid: httpx.Response(
                200,
                content=(
                    f"{digest if valid else '0' * 64}  {updater.ASSET}\n".encode()
                    if request.url.path.endswith("SHA256SUMS.txt")
                    else payload
                ),
            )
        )
        with httpx.Client(transport=transport) as client:
            if valid:
                machine.stage(client)
                assert machine.snapshot()["state"] == "ready"
            else:
                with pytest.raises(ValueError):
                    machine.stage(client)
                assert not calls
                assert not list(machine.data.glob("studio-update-*"))
    assert (installed / updater.EXE).read_text() == "exe-1.0.0"


@pytest.mark.parametrize(
    "installed,setup,accepted",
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
    installed: tuple[str, str],
    setup: tuple[str, str],
    accepted: bool,
) -> None:
    signatures = {tmp_path / "installed.exe": installed, tmp_path / "setup.exe": setup}
    monkeypatch.setattr(updater, "authenticode", lambda path: signatures[path])
    if accepted:
        updater.verify_signature(tmp_path / "setup.exe", tmp_path / "installed.exe")
    else:
        with pytest.raises(ValueError):
            updater.verify_signature(tmp_path / "setup.exe", tmp_path / "installed.exe")


def test_bad_signature_stops_before_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installed = tmp_path / "current"
    bundle(installed, "1.0.0")
    monkeypatch.setattr(updater, "installation", lambda: installed)
    monkeypatch.setattr(
        updater, "authenticode", lambda path: ("Valid", "CN=A") if path.parent == installed else ("NotSigned", "")
    )
    monkeypatch.setattr(updater, "run_setup", lambda *_a, **_k: pytest.fail("unsigned setup must not run"))
    machine = updater.Updater(tmp_path / "data")
    machine._release = updater.release_info(release("1.1.0"), "1.0.0")
    payload = b"setup"
    digest = hashlib.sha256(payload).hexdigest()
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            content=f"{digest}  {updater.ASSET}\n".encode() if request.url.path.endswith("SHA256SUMS.txt") else payload,
        )
    )
    with httpx.Client(transport=transport) as client, pytest.raises(ValueError):
        machine.stage(client)
    assert not list(machine.data.glob("studio-update-*"))
    assert (installed / updater.EXE).read_text() == "exe-1.0.0"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Authenticode")
def test_authenticode_reports_unsigned_file(tmp_path: Path) -> None:
    unsigned = tmp_path / "unsigned path's & file.exe"
    unsigned.write_bytes(b"MZ not signed")
    status, subject = updater.authenticode(unsigned)
    assert status != "Valid"
    assert subject == ""


def test_custom_data_under_runtime_is_staged_outside_install(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    installed = tmp_path / "installed"
    bundle(installed, "1.0.0")
    monkeypatch.setattr(updater, "installation", lambda: installed)
    machine = updater.Updater(installed / "_internal" / "user-data")
    machine._release = updater.release_info(release("1.1.0"), "1.0.0")
    payload = b"setup"
    digest = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(updater, "run_setup", lambda executable, target, **_: bundle(target, "1.1.0"))
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            content=f"{digest}  {updater.ASSET}\n".encode() if request.url.path.endswith("SHA256SUMS.txt") else payload,
        )
    )
    with httpx.Client(transport=transport) as client:
        machine.stage(client)
    assert machine._plan is not None
    try:
        assert not machine._plan.resolve().is_relative_to(installed.resolve())
        assert machine.snapshot()["state"] == "ready"
    finally:
        shutil.rmtree(machine._plan.parent)


def test_download_failure_does_not_modify_install(tmp_path: Path) -> None:
    machine = updater.Updater(tmp_path / "data")
    machine._release = updater.release_info(release(), "1.0.0")
    with (
        httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(503))) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        machine.stage(client)
    assert not machine.data.exists()


def test_unavailable_release_has_error_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real_client = httpx.Client
    monkeypatch.setattr(
        updater.httpx,
        "Client",
        lambda **_: real_client(
            transport=httpx.MockTransport(lambda _: httpx.Response(503)),
        ),
    )
    machine = updater.Updater(tmp_path)
    machine._work(False)
    assert machine.snapshot()["state"] == "error"
    assert "503" in machine.snapshot()["message"]


def test_active_production_cannot_install_or_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    controller = Controller(tmp_path)
    controller._jobs["active"] = {"status": "running", "title": "course"}
    monkeypatch.setattr(controller.updater, "launch", lambda: pytest.fail("must not launch"))
    controller.request_exit = lambda: pytest.fail("must not exit")
    with pytest.raises(RuntimeError):
        controller.install_update()
    assert not controller._closing
    assert controller._jobs["active"]["status"] == "running"


def test_helper_installs_and_restarts_after_parent_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path, target, _ = plan(tmp_path)
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(updater, "run_setup", lambda setup, destination: bundle(destination, "1.1.0", extra=True))
    monkeypatch.setattr(updater, "health_check", lambda _: None)
    monkeypatch.setenv("PYINSTALLER_SUPPRESS_SPLASH_SCREEN", "1")
    launches = []
    environments: list[dict[str, str]] = []

    def launch(command: list[str], **kwargs: dict[str, str]) -> None:
        launches.append(command)
        environments.append(kwargs["env"])

    monkeypatch.setattr(updater.subprocess, "Popen", launch)
    assert updater.run_helper(path) == 0
    assert launches == [[str(target / updater.EXE)]]
    # The restarted Studio is user-visible and shows its startup splash again.
    assert "PYINSTALLER_SUPPRESS_SPLASH_SCREEN" not in environments[0]
    assert json.loads((tmp_path / "data" / "update-result.json").read_text())["state"] == "installed"


def test_helper_reports_rollback_and_restarts_old_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path, target, _ = plan(tmp_path)
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(updater, "run_setup", lambda setup, destination: bundle(destination, "1.1.0", extra=True))

    def failure(_: Path) -> None:
        raise RuntimeError("bad GUI startup")

    monkeypatch.setattr(updater, "health_check", failure)
    launches = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda command, **_: launches.append(command))
    assert updater.run_helper(path) == 1
    assert (target / updater.EXE).read_text() == "exe-1.0.0"
    assert launches == [[str(target / updater.EXE)]]
    assert json.loads((tmp_path / "data" / "update-result.json").read_text())["state"] == "error"


def test_failed_rollback_keeps_journal_and_does_not_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path, _, _ = plan(tmp_path)
    (tmp_path / "data").mkdir()

    def failure(*_: object) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(updater, "run_setup", failure)
    monkeypatch.setattr(updater, "rollback", failure)
    monkeypatch.setattr(
        updater.subprocess, "Popen", lambda *_args, **_kw: pytest.fail("must not start partial install")
    )
    assert updater.run_helper(path) == 1
    assert (tmp_path / "journal.json").exists()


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


def release_for(version: str, *names: str) -> dict:
    data = release(version)
    tag = data["tag_name"]
    data["assets"] = [
        {"name": name, "browser_download_url": f"https://github.com/{updater.REPO}/releases/download/{tag}/{name}"}
        for name in (*names, "SHA256SUMS.txt")
    ]
    return data


X64_SETUP = "LearnOnTheRoad-Studio-Setup-windows-x64.exe"
ARM64_SETUP = "LearnOnTheRoad-Studio-Setup-windows-arm64.exe"
X64_V2 = "LearnOnTheRoad-Studio-Setup-2.0.0-windows-x64.exe"
ARM64_V2 = "LearnOnTheRoad-Studio-Setup-2.0.0-windows-arm64.exe"


@pytest.mark.parametrize("architecture,asset", [("x64", X64_V2), ("arm64", ARM64_V2)])
def test_release_prefers_exact_versioned_setup(architecture: str, asset: str) -> None:
    data = release_for("2.0.0", X64_V2, ARM64_V2, X64_SETUP, ARM64_SETUP)
    found = updater.release_info(data, "1.0.0", architecture)
    assert found is not None
    assert found["asset"] == asset
    assert found["download"].endswith("/v2.0.0/" + asset)
    digests = {X64_V2: "a" * 64, ARM64_V2: "b" * 64, X64_SETUP: "c" * 64, ARM64_SETUP: "d" * 64}
    manifest = "".join(f"{digest}  {name}\n" for name, digest in digests.items())
    assert updater.checksum(manifest, found["asset"]) == digests[asset]


def test_versioned_setup_of_another_version_or_architecture_is_not_used() -> None:
    other = "LearnOnTheRoad-Studio-Setup-1.9.0-windows-x64.exe"
    with pytest.raises(ValueError):
        updater.release_info(release_for("2.0.0", other), "1.0.0", "x64")
    with pytest.raises(ValueError):
        updater.release_info(release_for("2.0.0", ARM64_V2), "1.0.0", "x64")
    with pytest.raises(ValueError):
        updater.release_info(release_for("2.0.0", X64_V2), "1.0.0", "arm64")
    # A legacy x64 setup must not stand in for a missing versioned ARM64 one.
    with pytest.raises(ValueError):
        updater.release_info(release_for("2.0.0", X64_V2, X64_SETUP), "1.0.0", "arm64")
    duplicate = release_for("2.0.0", X64_V2, X64_V2)
    with pytest.raises(ValueError):
        updater.release_info(duplicate, "1.0.0", "x64")


@pytest.mark.parametrize("architecture,asset", [("x64", X64_SETUP), ("arm64", ARM64_SETUP)])
def test_legacy_unversioned_release_selects_installed_architecture(architecture: str, asset: str) -> None:
    # Releases up to v0.1.6 published unversioned setup names.
    found = updater.release_info(release_for("2.0.0", X64_SETUP, ARM64_SETUP), "1.0.0", architecture)
    assert found is not None
    assert found["asset"] == asset
    assert found["download"].endswith("/v2.0.0/" + asset)
    digests = {X64_SETUP: "a" * 64, ARM64_SETUP: "b" * 64}
    manifest = "".join(f"{digest}  {name}\n" for name, digest in digests.items())
    assert updater.checksum(manifest, found["asset"]) == digests[asset]


def test_release_without_matching_architecture_is_not_substituted() -> None:
    with pytest.raises(ValueError):
        updater.release_info(release_for("2.0.0", X64_SETUP), "1.0.0", "arm64")
    with pytest.raises(ValueError):
        updater.release_info(release_for("2.0.0", ARM64_SETUP), "1.0.0", "x64")
    with pytest.raises(ValueError):
        updater.release_info(release_for("2.0.0", X64_SETUP), "1.0.0", "x86")


def test_installed_architecture_follows_manifest_not_os(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # An x64 Studio emulated on ARM64 Windows keeps receiving x64 setups.
    monkeypatch.setattr(runtime.platform, "machine", lambda: "ARM64")
    updater.write_json(tmp_path / updater.INVENTORY, {"version": "1.0.0", "files": [updater.EXE]})
    assert updater.installed_architecture(tmp_path) == "x64"
    updater.write_json(
        tmp_path / updater.INVENTORY, {"version": "1.0.0", "architecture": "arm64", "files": [updater.EXE]}
    )
    assert updater.installed_architecture(tmp_path) == "arm64"
    updater.write_json(tmp_path / updater.INVENTORY, {"version": "1.0.0", "architecture": "x86", "files": []})
    with pytest.raises(ValueError):
        updater.installed_architecture(tmp_path)
    (tmp_path / updater.INVENTORY).unlink()
    assert updater.installed_architecture(tmp_path) == "arm64"


def test_staged_setup_must_match_installed_architecture(tmp_path: Path) -> None:
    bundle(tmp_path, "1.1.0")
    updater.validate_stage(tmp_path, "1.1.0", "x64")
    with pytest.raises(ValueError):
        updater.validate_stage(tmp_path, "1.1.0", "arm64")
    data = json.loads((tmp_path / updater.INVENTORY).read_text())
    updater.write_json(tmp_path / updater.INVENTORY, {**data, "architecture": "arm64"})
    updater.validate_stage(tmp_path, "1.1.0", "arm64")
    with pytest.raises(ValueError):
        updater.validate_stage(tmp_path, "1.1.0", "x64")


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
