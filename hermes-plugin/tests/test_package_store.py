from __future__ import annotations

import base64
import hashlib
import os
import time
import zipfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from carlearn.core.fsutil import check_id, new_id
from carlearn.core.package import PackageError, Signer, inspect_package, sha256_file
from carlearn.core.store import PackageRecord, PackageStore

from .conftest import write_package


def test_inspect_valid_package(tmp_path: Path) -> None:
    info = inspect_package(write_package(tmp_path / "p.clpkg"), 10_000_000)
    assert (info.course_id, info.title, info.language, info.duration_ms, info.chapter_count) == (
        "ab-730",
        "AB-730 Grundlagen",
        "de",
        180_000,
        2,
    )


@pytest.mark.parametrize(
    "extra",
    [
        {"../evil.mp3": b"x"},
        {"/abs.mp3": b"x"},
        {"index.html": b"<script>"},
        {"visual/a.svg": b"<svg/>"},
    ],
)
def test_inspect_rejects_bad_entries(tmp_path: Path, extra: dict[str, bytes]) -> None:
    with pytest.raises(PackageError):
        inspect_package(write_package(tmp_path / "p.clpkg", extra=extra), 10_000_000)


def test_inspect_rejects_size_format_and_id(tmp_path: Path) -> None:
    package = write_package(tmp_path / "p.clpkg")
    with pytest.raises(PackageError, match="zu groß"):
        inspect_package(package, 10)
    (tmp_path / "no.zip").write_bytes(b"not a zip")
    with pytest.raises(PackageError, match="ZIP"):
        inspect_package(tmp_path / "no.zip", 10_000)
    with pytest.raises(PackageError, match="Kurs-ID"):
        inspect_package(write_package(tmp_path / "id.clpkg", course_id="../x"), 10_000_000)
    with pytest.raises(PackageError, match="Format"):
        inspect_package(write_package(tmp_path / "f.clpkg", durations=()), 10_000_000)
    with zipfile.ZipFile(tmp_path / "m.clpkg", "w") as archive:
        archive.writestr("cues.json", "{}")
    with pytest.raises(PackageError, match="fehlt"):
        inspect_package(tmp_path / "m.clpkg", 10_000_000)
    with zipfile.ZipFile(tmp_path / "j.clpkg", "w") as archive:
        archive.writestr("cues.json", "{}")
        archive.writestr("manifest.json", "[1]")
    with pytest.raises(PackageError, match="JSON-Objekt"):
        inspect_package(tmp_path / "j.clpkg", 10_000_000)


def test_signer_signs_manifest_digest_and_persists_key(tmp_path: Path) -> None:
    source = write_package(tmp_path / "src.clpkg", extra={"signature.ed25519": b"old"})
    signer = Signer(tmp_path / "keys" / "k.pem")
    sha = signer.sign_package(source, tmp_path / "signed.clpkg")
    assert sha == sha256_file(tmp_path / "signed.clpkg")
    with zipfile.ZipFile(tmp_path / "signed.clpkg") as archive:
        names = archive.namelist()
        manifest = archive.read("manifest.json")
        signature = base64.b64decode(archive.read("signature.ed25519"))
    assert names.count("signature.ed25519") == 1
    Ed25519PublicKey.from_public_bytes(signer.public_key_raw()).verify(signature, hashlib.sha256(manifest).digest())
    again = Signer(tmp_path / "keys" / "k.pem")
    assert again.fingerprint() == signer.fingerprint()
    assert base64.b64decode(again.public_key_b64()) == signer.public_key_raw()
    if os.name == "posix":
        assert (tmp_path / "keys" / "k.pem").stat().st_mode & 0o777 == 0o600


def _record(package_id: str, size: int, created: float) -> PackageRecord:
    return PackageRecord(package_id, "c", "T", "de", 1, 1, size, "0" * 64, "https://x", created)


def _stage(store: PackageStore, size: int) -> Path:
    path = store.root / f".{new_id()}.tmp"
    path.write_bytes(b"x" * size)
    return path


def test_store_quota_eviction_and_delete(tmp_path: Path) -> None:
    store = PackageStore(tmp_path / "s", quota_bytes=100, max_packages=2)
    ids = [new_id() for _ in range(3)]
    store.add(ids[0], _stage(store, 40), _record(ids[0], 40, 1))
    store.add(ids[1], _stage(store, 40), _record(ids[1], 40, 2))
    assert store.add(ids[2], _stage(store, 40), _record(ids[2], 40, 3)) == [ids[0]]
    assert [r.id for r in store.records()] == [ids[2], ids[1]]
    assert store.usage() == {"count": 2, "bytes": 80, "quota_bytes": 100}
    with pytest.raises(ValueError, match="Speicherkontingent"):
        store.add(new_id(), _stage(store, 1), _record(new_id(), 101, 4))
    assert store.get(ids[1]) is not None
    assert store.delete(ids[1]) is True
    assert store.delete(ids[1]) is False
    assert store.get(ids[1]) is None
    with pytest.raises(ValueError, match="ID"):
        store.file_path("../../etc/passwd")


def test_store_sweeps_orphans(tmp_path: Path) -> None:
    store = PackageStore(tmp_path / "s", quota_bytes=100, max_packages=5)
    orphan = store.root / f"{new_id()}.clpkg"
    orphan.write_bytes(b"x")
    temp = store.root / ".x.tmp"
    temp.write_bytes(b"x")
    fresh = store.root / ".fresh.tmp"
    fresh.write_bytes(b"x")
    old = time.time() - 2 * 86400
    os.utime(orphan, (old, old))
    os.utime(temp, (old, old))
    store.sweep_orphans()
    assert not orphan.exists()
    assert not temp.exists()
    assert fresh.exists()
    assert store.records() == []


def test_check_id() -> None:
    assert check_id(new_id())
    for bad in ("", "ABC", "../x", None, "a" * 33):
        with pytest.raises(ValueError, match="ID"):
            check_id(bad)
