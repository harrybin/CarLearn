"""Velopack updates from this repository's public releases, applied only after the user confirms."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import psutil

from learnontheroad_desktop.i18n import tr

REPO = "harrybin/LearnOnTheRoad"
PACK_ID = "LearnOnTheRoadStudio"
# Feed and packages of the newest stable release; GitHub's "latest" skips drafts and pre-releases.
FEED = f"https://github.com/{REPO}/releases/latest/download"
ARCHITECTURES = ("x64", "arm64")
EXE = "LearnOnTheRoad-Studio.exe"
INVENTORY = "studio-install.json"
PENDING = "update-pending.json"
SHORTCUT = "LearnOnTheRoad Studio.lnk"
# Inno Setup installs up to v0.1.6 (per user, AppId from the former installer.iss).
LEGACY_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{69A24659-EC80-4541-8EAE-D2743FB04339}_is1"
VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?")
TIMEOUT_MS = 20 * 60 * 1000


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


def manifest_architecture(data: Any) -> str:
    """Build architecture recorded at packaging; manifests before ARM64 support were x64-only."""
    value = data.get("architecture", "x64") if isinstance(data, dict) else None
    if value not in ARCHITECTURES:
        raise ValueError(tr("update.archive"))
    return str(value)


def installed_architecture(root: Path | None = None) -> str:
    """Updates follow the installed build, not the OS: x64 Studio on ARM64 Windows keeps x64 packages."""
    if getattr(sys, "frozen", False) or root is not None:
        path = (root or installation()) / INVENTORY
        if path.exists():
            return manifest_architecture(json.loads(path.read_text(encoding="utf-8")))
    from learnontheroad_desktop.runtime import process_architecture

    return process_architecture()


def channel(architecture: str) -> str:
    """Velopack channel; each architecture has its own feed, so updates never cross architectures."""
    if architecture not in ARCHITECTURES:
        raise ValueError(tr("update.archive"))
    return f"win-{architecture}"


def package_name(version: str, architecture: str) -> str:
    return f"{PACK_ID}-{version}-{channel(architecture)}-full.nupkg"


def setup_name(version: str, architecture: str) -> str:
    channel(architecture)
    return f"LearnOnTheRoad-Studio-Setup-{version}-windows-{architecture}.exe"


def target_version(asset: Any, current: str, architecture: str) -> str | None:
    """Validated newer stable version of a feed asset, or None when it is not newer."""
    version = getattr(asset, "Version", None)
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(tr("update.release"))
    if version_key(version) <= version_key(current):
        return None
    if (
        getattr(asset, "PackageId", None) != PACK_ID
        or getattr(asset, "Type", None) != "Full"
        or getattr(asset, "FileName", None) != package_name(version, architecture)
        or not re.fullmatch(r"[0-9A-Fa-f]{64}", str(getattr(asset, "SHA256", "")))
    ):
        raise ValueError(tr("update.release"))
    return version


class FeedAsset:
    """Feed entry with the field names of velopack.VelopackAsset."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.PackageId: Any = data.get("PackageId")
        self.Version: Any = data.get("Version")
        self.Type: Any = data.get("Type")
        self.FileName: Any = data.get("FileName")
        self.SHA256: Any = data.get("SHA256")


def feed_latest(data: Any, current: str, architecture: str) -> FeedAsset | None:
    """Newest full release in a releases.win-<arch>.json feed; used where Velopack is not installed."""
    if not isinstance(data, dict) or not isinstance(data.get("Assets"), list):
        raise ValueError(tr("update.release"))
    full = [FeedAsset(item) for item in data["Assets"] if isinstance(item, dict) and item.get("Type") == "Full"]
    if not full:
        raise ValueError(tr("update.release"))
    for asset in full:
        target_version(asset, "0.0.0", architecture)
    newest = max(full, key=lambda asset: version_key(str(asset.Version)))
    return newest if target_version(newest, current, architecture) else None


def checksum(text: str, name: str) -> str:
    matches = []
    for line in text.splitlines():
        match = re.fullmatch(r"([a-fA-F0-9]{64}) [ *](.+)", line)
        if match and match[2] == name:
            matches.append(match[1].lower())
    if len(matches) != 1:
        raise ValueError(tr("update.checksum"))
    return matches[0]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024**2), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


def verify_signature(package: Path, installed: Path) -> None:
    """Signed installations only accept packages whose Studio EXE is validly signed by the same publisher."""
    status, subject = authenticode(installed)
    if status != "Valid":
        return  # Unsigned builds (PR/local or before signing was configured) rely on the checksums.
    with tempfile.TemporaryDirectory(prefix="studio-update-") as work:
        candidate = Path(work) / EXE
        try:
            with zipfile.ZipFile(package) as archive, archive.open(f"lib/app/{EXE}") as source:
                candidate.write_bytes(source.read())
        except (KeyError, OSError, zipfile.BadZipFile) as error:
            raise ValueError(tr("update.archive")) from error
        package_status, package_subject = authenticode(candidate)
    if package_status != "Valid" or package_subject != subject:
        raise ValueError(tr("update.signature"))


def velopack_manager() -> Any | None:
    """UpdateManager of a Setup-installed Studio; None for source runs and unpacked builds."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    import velopack

    try:
        manager = velopack.UpdateManager(
            velopack.HttpSource(FEED, velopack.HttpOptions(Headers=[], TimeoutMilliseconds=TIMEOUT_MS))
        )
    except Exception:  # Velopack raises when Studio was not installed by its Setup.
        return None
    return None if manager.get_is_portable() else manager


def legacy_installation() -> Path | None:
    """Install directory of a pre-Velopack (Inno Setup) Studio, if one is registered."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LEGACY_KEY) as key:
            location = Path(str(winreg.QueryValueEx(key, "InstallLocation")[0]))
    except OSError:
        return None
    return location if (location / "unins000.exe").is_file() else None


def remove_legacy(
    location: Path,
    programs: Path,
    run: Callable[..., Any] = subprocess.run,
    running: Callable[[Path], bool] | None = None,
) -> bool:
    """Silently uninstall the old Inno Setup copy; user data lives elsewhere and stays untouched.

    Both installers use the same Start menu shortcut name, so the Velopack shortcut is restored afterwards.
    """
    uninstaller = location / "unins000.exe"
    if not uninstaller.is_file() or (running or legacy_running)(location):
        return False
    shortcut = programs / SHORTCUT
    saved = shortcut.read_bytes() if shortcut.is_file() else None
    try:
        result = run(
            [str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
            timeout=300,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        # The uninstaller finishes in a second process; wait until it removed itself.
        for _ in range(60):
            if not uninstaller.exists():
                break
            time.sleep(0.5)
    finally:
        if saved is not None and not shortcut.exists():
            shortcut.write_bytes(saved)
    return getattr(result, "returncode", 1) == 0 and not uninstaller.exists()


def legacy_running(location: Path) -> bool:
    target = os.path.normcase(str(location / EXE))
    for process in psutil.process_iter(["exe"]):
        exe = process.info.get("exe")
        if exe and os.path.normcase(exe) == target:
            return True
    return False


def migrate_legacy() -> bool:
    location = legacy_installation()
    if location is None:
        return False
    programs = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"
    try:
        return remove_legacy(location, programs)
    except Exception:
        return False  # The old copy stays usable; docs describe removing it manually.


class Updater:
    def __init__(self, data: Path, manager: Any | None = None, migrate: bool = True) -> None:
        self.data = data
        self._lock = threading.Lock()
        self._manager = manager if manager is not None else velopack_manager()
        self._info: Any = None
        self._target: Any = None
        self.state: dict[str, Any] = {
            "state": "idle",
            "current": installed_version(),
            "architecture": installed_architecture(),
            "supported": self._manager is not None,
        }
        self._pending_result()
        if migrate and self._manager is not None:
            threading.Thread(target=migrate_legacy, daemon=True).start()

    def _pending_result(self) -> None:
        pending = self.data / PENDING
        if not pending.exists():
            return
        try:
            expected = json.loads(pending.read_text(encoding="utf-8"))["version"]
            if expected == self.state["current"]:
                self.state.update(state="installed", message=tr("update.installed"))
            else:
                self.state.update(state="error", message=tr("update.failed", error=tr("update.notApplied")))
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.state.update(state="error", message=tr("update.failed", error=str(error)))
        pending.unlink(missing_ok=True)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self.state.copy()

    def _set(self, **values: Any) -> None:
        with self._lock:
            self.state.update(values)

    def begin(self, download: bool = False) -> None:
        with self._lock:
            if self.state["state"] in {"checking", "downloading", "verifying", "restarting"}:
                raise RuntimeError(tr("update.busy"))
            if download and (self._manager is None or self._info is None):
                raise RuntimeError(tr("update.unsupported"))
            self.state.update(state="downloading" if download else "checking", message="", progress=0)
        threading.Thread(target=self._work, args=(download,), daemon=True).start()

    def _work(self, download: bool) -> None:
        try:
            if download:
                self.download()
            else:
                self.check()
        except Exception as error:
            self._set(state="error", message=tr("update.failed", error=str(error)))

    def check(self) -> None:
        current, architecture = self.state["current"], self.state["architecture"]
        self._info = self._target = None
        if self._manager is not None:
            info = self._manager.check_for_updates()
            target = info.TargetFullRelease if info is not None else None
            if target is not None and target_version(target, current, architecture):
                self._info, self._target = info, target
        else:
            with httpx.Client(
                timeout=60, follow_redirects=True, headers={"User-Agent": "LearnOnTheRoad-Studio"}
            ) as client:
                response = client.get(f"{FEED}/releases.{channel(architecture)}.json")
                if response.status_code == 404:
                    raise ValueError(tr("update.release"))
                response.raise_for_status()
                if len(response.content) > 1024**2:
                    raise ValueError(tr("update.release"))
                self._target = feed_latest(response.json(), current, architecture)
        self._set(
            state="available" if self._target else "current",
            available=self._target.Version if self._target else "",
        )

    def download(self) -> None:
        manager, info, target = self._manager, self._info, self._target
        if manager is None or info is None or target is None:
            raise RuntimeError(tr("update.release"))
        manager.download_updates(info, lambda value: self._set(progress=max(0, min(99, int(value)))))
        self._set(state="verifying")
        with httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": "LearnOnTheRoad-Studio"}) as client:
            response = client.get(f"https://github.com/{REPO}/releases/download/v{target.Version}/SHA256SUMS.txt")
            response.raise_for_status()
            if len(response.content) > 1024**2:
                raise ValueError(tr("update.checksum"))
        expected = checksum(response.text, target.FileName)
        package = installation().parent / "packages" / target.FileName
        if not package.is_file():
            raise ValueError(tr("update.archive"))
        # Velopack already checked the feed's SHA-256; the release's published SHA256SUMS.txt must agree.
        if file_sha256(package) != expected or expected != str(target.SHA256).lower():
            raise ValueError(tr("update.checksum"))
        verify_signature(package, installation() / EXE)
        self._set(state="ready", progress=100)

    def launch(self) -> None:
        if self.snapshot()["state"] != "ready" or self._manager is None or self._info is None:
            raise RuntimeError(tr("update.notReady"))
        self.data.mkdir(parents=True, exist_ok=True)
        pending = self.data / PENDING
        pending.write_text(json.dumps({"version": self._target.Version}), encoding="utf-8")
        try:
            # Update.exe waits for Studio to exit, replaces the program, then restarts it.
            self._manager.wait_exit_then_apply_updates(self._info, silent=False, restart=True)
        except Exception:
            pending.unlink(missing_ok=True)
            raise
        self._set(state="restarting")
