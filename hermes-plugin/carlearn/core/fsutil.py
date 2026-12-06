"""Small filesystem helpers: safe ids, atomic JSON writes and a cross-process lock."""

from __future__ import annotations

import contextlib
import json
import re
import secrets
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"^[a-f0-9]{32}$")

_thread_locks: dict[str, threading.Lock] = {}
_thread_locks_guard = threading.Lock()


def new_id() -> str:
    return secrets.token_hex(16)


def check_id(value: object) -> str:
    """Return ``value`` if it is a well-formed id; the only gate between user input and file names."""
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValueError("Ungültige ID.")
    return value


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for attempt in range(20):
        try:
            tmp.replace(path)
            return
        except PermissionError:  # pragma: no cover - Windows: target briefly open by a reader
            if attempt == 19:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.01)


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


@contextlib.contextmanager
def file_lock(path: Path) -> Iterator[None]:
    """Exclusive lock shared by threads of this process and (on POSIX) by other processes."""
    key = str(path)
    with _thread_locks_guard:
        lock = _thread_locks.setdefault(key, threading.Lock())
    with lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a+") as handle:
            if sys.platform == "win32":  # pragma: no cover - Windows development only
                yield
                return
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
