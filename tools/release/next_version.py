"""Computes the next LearnOnTheRoad Android release version from the latest vX.Y.Z[-suffix] git tag.

Usage: python tools/release/next_version.py patch|minor|major
Prints GitHub Actions outputs: version, tag, version_code.

Pre-release tags such as v0.1.0-beta.2 count as their base version, so the first automated release after
them is 0.1.1. versionCode = major*1_000_000 + minor*10_000 + patch*100: it grows with every version and is
always above the codes already used on Play (the first manual upload was versionCode 5)."""

from __future__ import annotations

import re
import subprocess
import sys

TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?$")
DEFAULT = (0, 1, 0)
LAST_MANUAL_VERSION_CODE = 5

Version = tuple[int, int, int]


def parse_tags(tags: list[str]) -> list[Version]:
    found: list[Version] = []
    for tag in tags:
        match = TAG.match(tag)
        if match:
            major, minor, patch = (int(part) for part in match.groups())
            found.append((major, minor, patch))
    return sorted(found)


def latest(tags: list[str]) -> Version:
    found = parse_tags(tags)
    return found[-1] if found else DEFAULT


def bump(version: Version, part: str) -> Version:
    major, minor, patch = version
    if part == "major":
        return major + 1, 0, 0
    if part == "minor":
        return major, minor + 1, 0
    if part == "patch":
        return major, minor, patch + 1
    raise SystemExit(f"unknown bump {part!r}: use patch, minor or major")


def version_code(version: Version) -> int:
    major, minor, patch = version
    if minor > 99 or patch > 99 or major > 2000:
        raise SystemExit("version out of range for the versionCode scheme")
    code = major * 1_000_000 + minor * 10_000 + patch * 100
    if code <= LAST_MANUAL_VERSION_CODE:
        raise SystemExit(f"versionCode {code} must be greater than {LAST_MANUAL_VERSION_CODE}")
    return code


def outputs(tags: list[str], part: str) -> dict[str, str]:
    version = bump(latest(tags), part)
    name = ".".join(str(n) for n in version)
    return {"version": name, "tag": f"v{name}", "version_code": str(version_code(version))}


def git_tags() -> list[str]:
    result = subprocess.run(["git", "tag", "--list", "v*"], capture_output=True, text=True, check=True)
    return result.stdout.split()


def main() -> None:
    for key, value in outputs(git_tags(), sys.argv[1] if len(sys.argv) > 1 else "patch").items():
        print(f"{key}={value}")


if __name__ == "__main__":
    main()
