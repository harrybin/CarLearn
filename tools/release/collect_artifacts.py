"""Collect every product into one flat directory, reject partial releases and select the public release assets.

The full set (AAB, mapping, upload certificate, standalone EXEs, Python distributions, ...) stays in the Actions
artifact. Only end-user downloads are published: the APK, the Windows desktop setups (x64, ARM64) with the Velopack
update package and feed the installed app updates from, one Hermes bundle (plugin, Studio wheel, locked constraints and
installer) and a SHA256SUMS.txt covering exactly those files.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import shutil
import tarfile
from pathlib import Path

HERMES_PLUGIN = "learnontheroad-hermes-plugin.tar.gz"
HERMES_INSTALLER = "learnontheroad-hermes-install.sh"
STUDIO_CONSTRAINTS = "learnontheroad_studio-constraints.txt"
DESKTOP_ARCHITECTURES = ("x64", "arm64")
DESKTOP_ZIPS = tuple(f"LearnOnTheRoad-Studio-windows-{arch}.zip" for arch in DESKTOP_ARCHITECTURES)
BUNDLE_INSTALLER = "install.sh"


def desktop_setups(version: str) -> tuple[str, ...]:
    """Versioned per-architecture setups; the Studio updater matches these names (legacy releases had no version)."""
    return tuple(f"LearnOnTheRoad-Studio-Setup-{version}-windows-{arch}.exe" for arch in DESKTOP_ARCHITECTURES)


def desktop_updates(version: str) -> tuple[str, ...]:
    """Velopack full packages and channel feeds; installed Studio downloads these from the latest release."""
    return tuple(
        name
        for arch in DESKTOP_ARCHITECTURES
        for name in (f"LearnOnTheRoadStudio-{version}-win-{arch}-full.nupkg", f"releases.win-{arch}.json")
    )


def collect(source: Path, dest: Path, version: str) -> list[str]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("release version must be X.Y.Z")
    expected = {
        f"LearnOnTheRoad-{version}.aab",
        f"LearnOnTheRoad-{version}.apk",
        f"LearnOnTheRoad-{version}-mapping.txt",
        f"LearnOnTheRoad-{version}-upload-certificate.pem",
        "learnontheroad_studio.exe",
        "LearnOnTheRoad-Studio.exe",
        *DESKTOP_ZIPS,
        *desktop_setups(version),
        *desktop_updates(version),
        HERMES_PLUGIN,
        HERMES_INSTALLER,
        STUDIO_CONSTRAINTS,
    }
    files: dict[str, Path] = {}
    for path in sorted(source.rglob("*")):
        if not path.is_file() or path.name == "SHA256SUMS.txt":
            continue
        name = path.name
        if name not in expected and not (
            name.startswith("learnontheroad_studio-") and name.endswith((".whl", ".tar.gz"))
        ):
            raise SystemExit(f"unexpected release artifact: {name}")
        if name in files:
            raise SystemExit(f"duplicate release artifact: {name}")
        if path.is_symlink() or path.stat().st_size == 0:
            raise SystemExit(f"empty or symlink release artifact: {name}")
        files[name] = path
    missing = expected - files.keys()
    for suffix in (".whl", ".tar.gz"):
        packages = [name for name in files if name.startswith("learnontheroad_studio-") and name.endswith(suffix)]
        if len(packages) != 1:
            raise SystemExit(f"expected exactly one Studio {suffix} distribution, found {len(packages)}")
    if missing:
        raise SystemExit(f"missing release artifacts: {', '.join(sorted(missing))}")
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit("release destination must be empty")
    dest.mkdir(parents=True, exist_ok=True)
    for name, path in files.items():
        shutil.copyfile(path, dest / name)
    write_checksums(dest, sorted(files))
    return sorted(files)


def hermes_bundle_name(version: str) -> str:
    return f"learnontheroad-hermes-plugin-{version}.tar.gz"


def write_checksums(folder: Path, names: list[str]) -> None:
    lines = []
    for name in names:
        with (folder / name).open("rb") as stream:
            lines.append(f"{hashlib.file_digest(stream, 'sha256').hexdigest()}  {name}\n")
    (folder / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8")


def _add_bytes(bundle: tarfile.TarFile, name: str, data: bytes, mode: int) -> None:
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime = len(data), mode, 0
    bundle.addfile(info, io.BytesIO(data))


def build_hermes_bundle(collected: Path, target: Path) -> None:
    """Plugin tree `carlearn/` at the top (same layout as the plugin archive) plus everything the installer needs."""
    wheels = sorted(collected.glob("learnontheroad_studio-*-py3-none-any.whl"))
    with tarfile.open(collected / HERMES_PLUGIN, "r:gz") as plugin, tarfile.open(target, "w:gz") as bundle:
        members = sorted(plugin.getmembers(), key=lambda m: m.name)
        for member in members:
            parts = Path(member.name).parts
            if member.name.startswith("/") or ".." in parts or parts[:1] != ("carlearn",):
                raise SystemExit(f"unexpected path in Hermes plugin archive: {member.name}")
            if member.isdir():
                continue
            if not member.isfile():
                raise SystemExit(f"Hermes plugin archive may only contain regular files: {member.name}")
            stream = plugin.extractfile(member)
            assert stream is not None
            _add_bytes(bundle, member.name, stream.read(), 0o644)
        _add_bytes(bundle, BUNDLE_INSTALLER, (collected / HERMES_INSTALLER).read_bytes(), 0o755)
        for name in (wheels[0].name, STUDIO_CONSTRAINTS):
            _add_bytes(bundle, name, (collected / name).read_bytes(), 0o644)


def select_public(collected: Path, public: Path, version: str) -> list[str]:
    if public.exists() and any(public.iterdir()):
        raise SystemExit("public release destination must be empty")
    public.mkdir(parents=True, exist_ok=True)
    names = [f"LearnOnTheRoad-{version}.apk", *desktop_setups(version), *desktop_updates(version)]
    for name in names:
        shutil.copyfile(collected / name, public / name)
    bundle = hermes_bundle_name(version)
    build_hermes_bundle(collected, public / bundle)
    names = sorted([*names, bundle])
    write_checksums(public, names)
    return names


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--public", type=Path, help="Directory for the public GitHub release assets")
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    for name in collect(args.source, args.dest, args.version):
        print(name)
    if args.public:
        for name in select_public(args.dest, args.public, args.version):
            print(f"public: {name}")


if __name__ == "__main__":
    main()
