"""Public-release updates, staged outside the installation and applied after exit."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

import httpx
import psutil
from filelock import FileLock

from learnontheroad_desktop.i18n import read_setting, resolve, set_language, tr
from learnontheroad_desktop.splash import launch_environment

REPO = "harrybin/LearnOnTheRoad"
ARCHITECTURES = ("x64", "arm64")
ASSET = "LearnOnTheRoad-Studio-Setup-windows-x64.exe"
EXE = "LearnOnTheRoad-Studio.exe"
INVENTORY = "studio-install.json"
MAX_DOWNLOAD = 2 * 1024**3
TOP_FILES = {
    EXE,
    EXE + ".config",
    "README.md",
    "THIRD-PARTY-NOTICES.md",
    "FONT-LICENSE-OFL.txt",
    INVENTORY,
    "unins000.exe",
    "unins000.dat",
}
VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?")


def version_key(value: str) -> tuple[int, int, int, int]:
    match = VERSION.fullmatch(value)
    if not match:
        raise ValueError(tr("update.version"))
    return int(match[1]), int(match[2]), int(match[3]), 0 if match[4] else 1


def installation() -> Path:
    return Path(sys.executable).resolve().parent


def installed_version(root: Path | None = None) -> str:
    if getattr(sys, "frozen", False) or root is not None:
        path = (root or installation()) / INVENTORY
        if path.exists():
            value = json.loads(path.read_text(encoding="utf-8"))["version"]
            if not isinstance(value, str):
                raise ValueError(tr("update.version"))
            version_key(value)
            return value
    from importlib.metadata import version

    return version("learnontheroad-desktop")


def asset_name(architecture: str, version: str | None = None) -> str:
    """Setup name for a release; releases up to v0.1.6 used the unversioned (legacy) name."""
    if architecture not in ARCHITECTURES:
        raise ValueError(tr("update.archive"))
    if version is None:
        return f"LearnOnTheRoad-Studio-Setup-windows-{architecture}.exe"
    return f"LearnOnTheRoad-Studio-Setup-{version}-windows-{architecture}.exe"


def manifest_architecture(data: Any) -> str:
    """Build architecture recorded by the setup; manifests before ARM64 support were x64-only."""
    value = data.get("architecture", "x64") if isinstance(data, dict) else None
    if value not in ARCHITECTURES:
        raise ValueError(tr("update.archive"))
    return str(value)


def installed_architecture(root: Path | None = None) -> str:
    """Updates follow the installed build, not the OS: x64 Studio on ARM64 Windows keeps x64 setups."""
    if getattr(sys, "frozen", False) or root is not None:
        path = (root or installation()) / INVENTORY
        if path.exists():
            return manifest_architecture(json.loads(path.read_text(encoding="utf-8")))
    from learnontheroad_desktop.runtime import process_architecture

    return process_architecture()


def safe_name(name: str) -> str:
    path = PurePosixPath(name)
    if (
        not name
        or "\\" in name
        or ":" in name
        or path.is_absolute()
        or any(part in {"", ".", ".."} or part.endswith((".", " ")) for part in name.split("/"))
        or any(re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", part) for part in path.parts)
        or any(ord(char) < 32 or char in '<>"|?*' for char in name)
        or (name not in TOP_FILES and (len(path.parts) < 2 or path.parts[0] != "_internal"))
    ):
        raise ValueError(tr("update.archive"))
    return name


def inventory(root: Path) -> tuple[str, set[str]]:
    data = json.loads((root / INVENTORY).read_text(encoding="utf-8"))
    version = data["version"]
    entries = data["files"]
    if not isinstance(version, str) or not isinstance(entries, list) or not entries or len(entries) > 30000:
        raise ValueError(tr("update.archive"))
    version_key(version)
    manifest_architecture(data)
    names = {safe_name(name) for name in entries if isinstance(name, str)}
    if (
        len(names) != len(entries)
        or len({name.casefold() for name in names}) != len(names)
        or EXE not in names
        or INVENTORY in names
    ):
        raise ValueError(tr("update.archive"))
    return version, names | {INVENTORY}


def release_info(data: Any, current: str, architecture: str = "x64") -> dict[str, str] | None:
    if (
        not isinstance(data, dict)
        or data.get("draft") is not False
        or data.get("prerelease") is not False
        or not isinstance(data.get("tag_name"), str)
        or not isinstance(data.get("assets"), list)
    ):
        raise ValueError(tr("update.release"))
    tag = data["tag_name"]
    match = VERSION.fullmatch(tag)
    if match is None or match[4]:
        raise ValueError(tr("update.release"))
    if version_key(tag) <= version_key(current):
        return None
    version = tag.lstrip("v")
    names = {asset.get("name") for asset in data["assets"] if isinstance(asset, dict)}
    # Exact target-version setup first; the legacy name only for older releases, never another architecture.
    versioned = asset_name(architecture, version)
    found: dict[str, str] = {
        "version": version,
        "asset": versioned if versioned in names else asset_name(architecture),
        "architecture": architecture,
    }
    for name, key in ((found["asset"], "download"), ("SHA256SUMS.txt", "checksums")):
        matches = [asset for asset in data["assets"] if isinstance(asset, dict) and asset.get("name") == name]
        expected = f"https://github.com/{REPO}/releases/download/{quote(tag, safe='')}/{name}"
        if len(matches) != 1 or matches[0].get("browser_download_url") != expected:
            raise ValueError(tr("update.release"))
        found[key] = expected
    return found


def checksum(text: str, name: str = ASSET) -> str:
    matches = []
    for line in text.splitlines():
        match = re.fullmatch(r"([a-fA-F0-9]{64}) [ *](.+)", line)
        if match and match[2] == name:
            matches.append(match[1].lower())
    if len(matches) != 1:
        raise ValueError(tr("update.checksum"))
    return matches[0]


def authenticode(path: Path) -> tuple[str, str]:
    """Return (status, signer subject) from Windows Authenticode verification."""
    if sys.platform != "win32":
        return "NotSupported", ""
    script = (
        "$s = Get-AuthenticodeSignature -LiteralPath $env:STUDIO_SIGNED_FILE; "
        "[Console]::Out.Write((@{status=[string]$s.Status; subject=[string]$s.SignerCertificate.Subject} | "
        "ConvertTo-Json -Compress))"
    )
    result = subprocess.run(  # noqa: S603
        [
            str(Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"),
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            script,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "STUDIO_SIGNED_FILE": str(path)},
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise ValueError(tr("update.signature"))
    data = json.loads(result.stdout)
    return str(data.get("status") or ""), str(data.get("subject") or "")


def verify_signature(setup: Path, installed: Path) -> None:
    """Signed installations only accept setups validly signed by the same publisher."""
    status, subject = authenticode(installed)
    if status != "Valid":
        return  # Unsigned builds (PR/local or before signing was configured) rely on the checksum.
    setup_status, setup_subject = authenticode(setup)
    if setup_status != "Valid" or setup_subject != subject:
        raise ValueError(tr("update.signature"))


def run_setup(setup: Path, target: Path, *, staging: bool = False) -> None:
    command = [
        str(setup),
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        "/CLOSEAPPLICATIONS",
        "/NOFORCECLOSEAPPLICATIONS",
        f"/DIR={target}",
        f"/LOG={target.parent / 'setup.log'}",
    ]
    if staging:
        command.append("/STAGEONLY")
    result = subprocess.run(command, timeout=300)  # noqa: S603
    if result.returncode:
        raise RuntimeError(tr("update.setup", code=result.returncode))


def validate_stage(destination: Path, expected_version: str, architecture: str = "x64") -> None:
    version, names = inventory(destination)
    for name in names:
        checked_target(destination, name)
    actual = {path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_file()}
    staged = manifest_architecture(json.loads((destination / INVENTORY).read_text(encoding="utf-8")))
    if (
        version != expected_version
        or staged != architecture
        or names != actual
        or not any(name.startswith("_internal/") for name in names)
    ):
        raise ValueError(tr("update.archive"))


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=True), encoding="utf-8")
    temporary.replace(path)


def owned_files(root: Path) -> set[str]:
    if (root / INVENTORY).exists():
        return inventory(root)[1]
    # Pre-updater portable releases reserve _internal for their bundled runtime.
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
        and (path.parent == root and path.name in TOP_FILES or path.relative_to(root).parts[0] == "_internal")
    }


def checked_target(root: Path, name: str) -> Path:
    if root.is_symlink() or any(parent.is_junction() for parent in (root, *root.parents)):
        raise ValueError(tr("update.archive"))
    root = root.resolve()
    target = root.joinpath(*PurePosixPath(safe_name(name)).parts)
    if (
        target.is_symlink()
        or target.resolve() != target.absolute()
        or any(parent.is_junction() for parent in (target, *target.parents) if parent.is_dir())
    ):
        raise ValueError(tr("update.archive"))
    return target


def replace_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".studio-update-tmp")
    if temporary.exists():
        raise FileExistsError(str(temporary))
    shutil.copy2(source, temporary)
    for attempt in range(40):
        try:
            temporary.replace(target)
            return
        except PermissionError:
            if attempt == 39:
                temporary.unlink()
                raise
            time.sleep(0.25)


def apply_transaction(
    plan_path: Path,
    health_check: Callable[[Path], None],
    installer: Callable[[Path, Path], None] | None = None,
) -> None:
    """Journal before writes; backup only owned files, preserve everything else."""
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    target, stage = Path(plan["target"]), Path(plan["stage"])
    _, new = inventory(stage)
    backup = plan_path.parent / "backup"
    journal = plan_path.parent / "journal.json"
    if journal.exists():
        rollback(target, backup, json.loads(journal.read_text(encoding="utf-8")))
        journal.unlink()
        raise RuntimeError(tr("update.recovered"))
    managed = (target / INVENTORY).exists()
    old = owned_files(target) - {"unins000.exe", "unins000.dat"}
    metadata = {"unins000.exe", "unins000.dat"}
    for name in old | new:
        path = checked_target(target, name)
        if name in new and path.exists() and name not in old:
            raise ValueError(tr("update.conflict", name=name))
    backup.mkdir()
    existing = [name for name in old | new | metadata if checked_target(target, name).is_file()]
    for name in existing:
        path = backup.joinpath(*PurePosixPath(name).parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(checked_target(target, name), path)
    changes = {"existing": existing, "new": sorted((new | metadata) - set(existing))}
    write_json(journal, changes)
    try:
        if installer:
            installer(Path(plan["setup"]), target)
        else:
            for name in sorted(new):
                replace_file(stage.joinpath(*PurePosixPath(name).parts), checked_target(target, name))
        if managed:
            for name in old - new:
                checked_target(target, name).unlink(missing_ok=True)
        health_check(target)
    except Exception as error:
        try:
            rollback(target, backup, changes)
        except Exception as recovery_error:
            raise RuntimeError(tr("update.rollback", error=str(recovery_error))) from error
        journal.unlink()
        raise
    journal.unlink()


def rollback(target: Path, backup: Path, changes: dict[str, list[str]]) -> None:
    for name in changes["existing"]:
        replace_file(backup.joinpath(*PurePosixPath(name).parts), checked_target(target, name))
    for name in changes["new"]:
        checked_target(target, name).unlink(missing_ok=True)


def health_check(target: Path) -> None:
    for flag in ("--selfcheck", "--smoke", "--gui-smoke"):
        result = subprocess.run(  # noqa: S603
            [str(target / EXE), flag],
            capture_output=True,
            timeout=180,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if result.returncode:
            raise RuntimeError(tr("update.health"))


def run_helper(plan_path: Path) -> int:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    set_language(resolve(read_setting(Path(plan["data"]))))
    result_path = Path(plan["data"]) / "update-result.json"
    try:
        try:
            parent = psutil.Process(plan["pid"])
            if parent.create_time() == plan["created"]:
                parent.wait(timeout=120)
        except psutil.NoSuchProcess:
            pass
        with FileLock(Path(plan["data"]) / "desktop.lock", timeout=120):
            apply_transaction(plan_path, health_check, run_setup)
            write_json(result_path, {"state": "installed", "message": tr("update.installed")})
    except Exception as error:
        recovery = plan_path.parent / "journal.json"
        write_json(
            result_path,
            {
                "state": "error",
                "message": tr("update.failed", error=str(error)) + f"\n{plan_path}",
            },
        )
        if recovery.exists():
            return 1  # Never restart a partially restored installation.
    try:
        subprocess.Popen([str(Path(plan["target"]) / EXE)], cwd=plan["target"], env=launch_environment())  # noqa: S603
    except OSError as error:
        write_json(result_path, {"state": "error", "message": tr("update.failed", error=str(error))})
        return 1
    return 0 if json.loads(result_path.read_text(encoding="utf-8"))["state"] == "installed" else 1


class Updater:
    def __init__(self, data: Path) -> None:
        self.data = data
        self._lock = threading.Lock()
        self._release: dict[str, str] | None = None
        self._plan: Path | None = None
        self.state: dict[str, Any] = {
            "state": "idle",
            "current": installed_version(),
            "architecture": installed_architecture(),
            "supported": sys.platform == "win32" and bool(getattr(sys, "frozen", False)),
        }
        result = data / "update-result.json"
        if result.exists():
            try:
                self.state.update(json.loads(result.read_text(encoding="utf-8")))
            except (OSError, ValueError) as error:
                self.state.update(state="error", message=tr("update.failed", error=str(error)))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self.state.copy()

    def _set(self, **values: Any) -> None:
        with self._lock:
            self.state.update(values)

    def begin(self, download: bool = False) -> None:
        with self._lock:
            if self.state["state"] in {"checking", "downloading", "verifying", "staging", "restarting"}:
                raise RuntimeError(tr("update.busy"))
            if download and (not self.state["supported"] or self._release is None):
                raise RuntimeError(tr("update.unsupported"))
            self.state.update(state="downloading" if download else "checking", message="", progress=0)
        threading.Thread(target=self._work, args=(download,), daemon=True).start()

    def _work(self, download: bool) -> None:
        try:
            with httpx.Client(
                timeout=60, follow_redirects=True, headers={"User-Agent": "LearnOnTheRoad-Studio"}
            ) as client:
                if download:
                    self.stage(client)
                else:
                    response = client.get(f"https://api.github.com/repos/{REPO}/releases/latest")
                    response.raise_for_status()
                    if len(response.content) > 1024**2:
                        raise ValueError(tr("update.release"))
                    self._release = release_info(response.json(), self.state["current"], self.state["architecture"])
                    self._plan = None
                    self._set(
                        state="available" if self._release else "current",
                        available=self._release["version"] if self._release else "",
                    )
        except Exception as error:
            self._set(state="error", message=tr("update.failed", error=str(error)))

    def stage(self, client: httpx.Client) -> None:
        release = self._release
        if release is None:
            raise RuntimeError(tr("update.release"))
        response = client.get(release["checksums"])
        response.raise_for_status()
        if len(response.content) > 1024**2:
            raise ValueError(tr("update.checksum"))
        expected = checksum(response.text, release["asset"])
        self.data.mkdir(parents=True, exist_ok=True)
        current = installation()
        staging_home = self.data.resolve()
        if staging_home.is_relative_to(current.resolve()):
            staging_home = Path(tempfile.gettempdir()).resolve()
        if staging_home.is_relative_to(current.resolve()):
            raise ValueError(tr("update.archive"))
        work = Path(tempfile.mkdtemp(prefix="studio-update-", dir=staging_home))
        try:
            archive = work / release["asset"]
            digest = hashlib.sha256()
            size = 0
            with client.stream("GET", release["download"]) as response:
                response.raise_for_status()
                if response.url.scheme != "https":
                    raise ValueError(tr("update.release"))
                total = int(response.headers.get("Content-Length", "0"))
                if total > MAX_DOWNLOAD:
                    raise ValueError(tr("update.archive"))
                with archive.open("xb") as output:
                    for chunk in response.iter_bytes(1024**2):
                        size += len(chunk)
                        if size > MAX_DOWNLOAD:
                            raise ValueError(tr("update.archive"))
                        output.write(chunk)
                        digest.update(chunk)
                        self._set(progress=min(99, int(size / total * 100)) if total else 0)
            self._set(state="verifying")
            if digest.hexdigest() != expected:
                raise ValueError(tr("update.checksum"))
            verify_signature(archive, current / EXE)
            stage = work / "stage"
            stage.mkdir()
            self._set(state="staging")
            run_setup(archive, stage, staging=True)
            validate_stage(stage, release["version"], release["architecture"])
            helper = work / "helper"
            helper.mkdir()
            checked_target(current, "_internal/python312.dll")
            shutil.copy2(current / EXE, helper / EXE)
            shutil.copy2(current / (EXE + ".config"), helper / (EXE + ".config"))
            shutil.copytree(current / "_internal", helper / "_internal")
            plan = work / "plan.json"
            write_json(
                plan,
                {
                    "target": str(current),
                    "stage": str(stage),
                    "setup": str(archive),
                    "data": str(self.data.resolve()),
                    "pid": os.getpid(),
                    "created": psutil.Process().create_time(),
                },
            )
            self._plan = plan
            self._set(state="ready", progress=100)
        except Exception:
            shutil.rmtree(work)
            raise

    def launch(self) -> None:
        if self.snapshot()["state"] != "ready" or self._plan is None:
            raise RuntimeError(tr("update.notReady"))
        executable = self._plan.parent / "helper" / EXE
        subprocess.Popen(  # noqa: S603
            [str(executable), "--apply-update", str(self._plan)],
            cwd=executable.parent,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        self._set(state="restarting")
