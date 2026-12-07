"""Package storage on the Hermes data volume with quota and oldest-first eviction."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .fsutil import check_id, file_lock, read_json, write_json_atomic
from .package import PackageError


@dataclass(frozen=True)
class PackageRecord:
    id: str
    course_id: str
    title: str
    language: str
    duration_ms: int
    chapter_count: int
    size: int
    sha256: str
    source_url: str
    created_at: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PackageRecord | None:
        try:
            return cls(
                id=check_id(data["id"]),
                course_id=str(data["course_id"]),
                title=str(data["title"]),
                language=str(data["language"]),
                duration_ms=int(data["duration_ms"]),
                chapter_count=int(data["chapter_count"]),
                size=int(data["size"]),
                sha256=str(data["sha256"]),
                source_url=str(data["source_url"]),
                created_at=float(data["created_at"]),
            )
        except (KeyError, TypeError, ValueError):
            return None


class PackageStore:
    def __init__(self, root: Path, quota_bytes: int, max_packages: int) -> None:
        self.root = root
        self.quota_bytes = quota_bytes
        self.max_packages = max_packages
        root.mkdir(parents=True, exist_ok=True)
        self._lock = root / ".lock"

    def file_path(self, package_id: str) -> Path:
        return self.root / f"{check_id(package_id)}.clpkg"

    def _meta_path(self, package_id: str) -> Path:
        return self.root / f"{check_id(package_id)}.json"

    def records(self) -> list[PackageRecord]:
        records = []
        for meta in self.root.glob("*.json"):
            data = read_json(meta)
            record = PackageRecord.from_dict(data) if data else None
            if record is not None and self.file_path(record.id).is_file():
                records.append(record)
        return sorted(records, key=lambda r: r.created_at, reverse=True)

    def get(self, package_id: str) -> PackageRecord | None:
        data = read_json(self._meta_path(package_id))
        record = PackageRecord.from_dict(data) if data else None
        if record is None or record.id != package_id or not self.file_path(package_id).is_file():
            return None
        return record

    def add(self, package_id: str, staged_file: Path, record: PackageRecord) -> list[str]:
        """Move ``staged_file`` into the store; returns the ids evicted to respect the quota."""
        if record.size > self.quota_bytes:
            raise PackageError.of("store.over_quota")
        with file_lock(self._lock):
            evicted = self._evict_for(record.size)
            staged_file.replace(self.file_path(package_id))
            write_json_atomic(self._meta_path(package_id), record.to_dict())
        return evicted

    def delete(self, package_id: str) -> bool:
        with file_lock(self._lock):
            return self._delete_unlocked(package_id)

    def _delete_unlocked(self, package_id: str) -> bool:
        found = False
        for path in (self.file_path(package_id), self._meta_path(package_id)):
            if path.exists():
                path.unlink()
                found = True
        return found

    def _evict_for(self, incoming: int) -> list[str]:
        records = sorted(self.records(), key=lambda r: r.created_at)
        used = sum(r.size for r in records)
        evicted: list[str] = []
        while records and (used + incoming > self.quota_bytes or len(records) + 1 > self.max_packages):
            oldest = records.pop(0)
            self._delete_unlocked(oldest.id)
            used -= oldest.size
            evicted.append(oldest.id)
        return evicted

    def usage(self) -> dict[str, int]:
        records = self.records()
        return {"count": len(records), "bytes": sum(r.size for r in records), "quota_bytes": self.quota_bytes}

    def sweep_orphans(self, max_age_seconds: float = 24 * 3600) -> None:
        """Remove stale temp files and package files without metadata (crash leftovers)."""
        now = time.time()
        for path in self.root.iterdir():
            if path.name == ".lock" or not path.is_file():
                continue
            orphan = path.suffix == ".clpkg" and not path.with_suffix(".json").exists()
            if (path.name.endswith(".tmp") or orphan) and now - path.stat().st_mtime > max_age_seconds:
                path.unlink(missing_ok=True)
