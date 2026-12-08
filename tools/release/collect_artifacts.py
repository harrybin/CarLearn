"""Collect every product into one flat release directory; reject partial releases."""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
from pathlib import Path

HERMES_PLUGIN = "learnontheroad-hermes-plugin.tar.gz"
HERMES_INSTALLER = "learnontheroad-hermes-install.sh"
STUDIO_CONSTRAINTS = "learnontheroad_studio-constraints.txt"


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
        "LearnOnTheRoad-Studio-windows-x64.zip",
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
    # Versioned plugin archive for pinning plus the unversioned name for releases/latest/download/... URLs.
    files[f"learnontheroad-hermes-plugin-{version}.tar.gz"] = files[HERMES_PLUGIN]
    checksums: list[str] = []
    for name, path in sorted(files.items()):
        target = dest / name
        shutil.copyfile(path, target)
        with target.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        checksums.append(f"{digest}  {name}\n")
    (dest / "SHA256SUMS.txt").write_text("".join(checksums), encoding="utf-8")
    return sorted(files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    for name in collect(args.source, args.dest, args.version):
        print(name)


if __name__ == "__main__":
    main()
