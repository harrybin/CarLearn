"""Validation, metadata extraction and Ed25519 signing of finished ``.clpkg`` files.

Signature (docs/package-format.md): ``signature.ed25519`` holds base64(Ed25519(sha256(manifest.json))),
signed over the 32 raw digest bytes. The key lives on the Hermes data volume and its public part is
pinned by the LearnOnTheRoad app on first connection.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .i18n import LocalizedError

MANIFEST = "manifest.json"
CUES = "cues.json"
SIGNATURE = "signature.ed25519"
MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = 2000
_SAFE_PATH = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_.-]+)*\.(mp3|png|webp|jpg)$")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class PackageError(LocalizedError, ValueError):
    """The pipeline produced something that is not a deliverable package."""


@dataclass(frozen=True)
class PackageInfo:
    course_id: str
    title: str
    language: str
    duration_ms: int
    chapter_count: int


def inspect_package(path: Path, max_bytes: int) -> PackageInfo:
    """Check the structural rules the app enforces too, so broken builds fail on the server."""
    size = path.stat().st_size
    if size > max_bytes:
        raise PackageError.of("package.too_big", mib=size // (1024 * 1024))
    if not zipfile.is_zipfile(path):
        raise PackageError.of("package.not_zip")
    with zipfile.ZipFile(path) as archive:
        infos = [i for i in archive.infolist() if not i.is_dir()]
        if len(infos) > MAX_ENTRIES:
            raise PackageError.of("package.too_many_files")
        names = set()
        for info in infos:
            name = info.filename
            if name in names:
                raise PackageError.of("package.duplicate", name=name)
            names.add(name)
            if name not in (MANIFEST, CUES, SIGNATURE) and not _SAFE_PATH.fullmatch(name):
                raise PackageError.of("package.forbidden_entry", name=repr(name))
        if MANIFEST not in names or CUES not in names:
            raise PackageError.of("package.missing_manifest")
        manifest = _read_json(archive, MANIFEST)
    chapters = manifest.get("chapters")
    course_id = manifest.get("id")
    if manifest.get("formatVersion") != 1 or not isinstance(chapters, list) or not chapters:
        raise PackageError.of("package.bad_format")
    if not isinstance(course_id, str) or not _ID.fullmatch(course_id):
        raise PackageError.of("package.bad_course_id")
    duration = sum(int(c.get("durationMs", 0)) for c in chapters if isinstance(c, dict))
    return PackageInfo(
        course_id=course_id,
        title=str(manifest.get("title", course_id))[:200],
        language=str(manifest.get("language", ""))[:16],
        duration_ms=max(0, duration),
        chapter_count=len(chapters),
    )


def _read_json(archive: zipfile.ZipFile, name: str) -> dict[str, Any]:
    info = archive.getinfo(name)
    if info.file_size > MAX_JSON_BYTES:
        raise PackageError.of("package.json_too_big", name=name)
    with archive.open(info) as handle:
        raw = handle.read(MAX_JSON_BYTES + 1)
    if len(raw) > MAX_JSON_BYTES:
        raise PackageError.of("package.json_too_big", name=name)
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise PackageError.of("package.json_invalid", name=name) from exc
    if not isinstance(data, dict):
        raise PackageError.of("package.json_not_object", name=name)
    return data


class Signer:
    """Ed25519 key stored as PKCS#8 PEM (0600) in the plugin data directory."""

    def __init__(self, key_path: Path) -> None:
        self._key_path = key_path
        self._key: Ed25519PrivateKey | None = None

    def _load(self) -> Ed25519PrivateKey:
        if self._key is not None:
            return self._key
        if self._key_path.exists():
            key = serialization.load_pem_private_key(self._key_path.read_bytes(), password=None)
            if not isinstance(key, Ed25519PrivateKey):
                raise PackageError.of("package.key_type")
        else:
            key = Ed25519PrivateKey.generate()
            pem = key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
            self._key_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._key_path.with_suffix(".tmp")
            tmp.write_bytes(pem)
            tmp.chmod(0o600)
            tmp.replace(self._key_path)
        self._key = key
        return key

    def public_key_raw(self) -> bytes:
        return self._load().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def public_key_b64(self) -> str:
        return base64.b64encode(self.public_key_raw()).decode("ascii")

    def fingerprint(self) -> str:
        return hashlib.sha256(self.public_key_raw()).hexdigest()

    def sign_package(self, source: Path, target: Path) -> str:
        """Copy ``source`` to ``target`` with a fresh ``signature.ed25519``; return the sha256 of ``target``."""
        with zipfile.ZipFile(source) as archive:
            manifest = archive.read(MANIFEST)
            signature = self._load().sign(hashlib.sha256(manifest).digest())
            with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as out:
                for info in archive.infolist():
                    if info.is_dir() or info.filename == SIGNATURE:
                        continue
                    compression = zipfile.ZIP_DEFLATED if info.filename.endswith(".json") else zipfile.ZIP_STORED
                    with archive.open(info) as src, out.open(_entry(info.filename, compression), "w") as dst:
                        while chunk := src.read(1024 * 1024):
                            dst.write(chunk)
                out.writestr(_entry(SIGNATURE, zipfile.ZIP_STORED), base64.b64encode(signature))
        return sha256_file(target)


def _entry(name: str, compression: int) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
    info.compress_type = compression
    return info


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()
