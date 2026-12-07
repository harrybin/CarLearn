"""Working directory for large files (packages, build workspaces, Studio caches), e.g. on a NAS share.

Without ``working_directory`` everything stays below the plugin data dir (previous layout). A configured
directory is never created or silently replaced by local storage: it must exist, carry the marker file
and be writable, otherwise the operation fails with a clear message. Keys, job state and the Studio
home (with Studio's own key) always stay in the protected plugin data dir.
"""

from __future__ import annotations

import contextlib
import os
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

MARKER = ".carlearn-workdir"
STUDIO_CACHE_DIRS = ("drafts", "voices")
OWN_ENTRIES = frozenset({MARKER, "packages", "work", "studio-cache"})
# Entries NAS systems or file servers add on their own (Synology, QNAP, Windows, macOS, ext4).
SYSTEM_ENTRIES = frozenset(
    {
        "@eaDir",
        "#recycle",
        "#snapshot",
        ".@__thumb",
        ".snapshot",
        "$RECYCLE.BIN",
        "System Volume Information",
        ".DS_Store",
        "._.DS_Store",
        "Thumbs.db",
        "desktop.ini",
        "lost+found",
    }
)
WRITE_PROBE_PREFIX = ".write-test-"


class WorkdirError(OSError):
    """The configured working directory is missing, unmounted, invalid or read-only."""


@dataclass(frozen=True)
class WorkingDirectory:
    root: Path
    custom: bool
    data_dir: Path

    @classmethod
    def from_setting(cls, data_dir: Path, configured: str) -> WorkingDirectory:
        value = configured.strip()
        if not value:
            return cls(data_dir, False, data_dir)
        return cls(Path(value), True, data_dir)

    @property
    def packages(self) -> Path:
        return self.root / "packages"

    @property
    def work(self) -> Path:
        return self.root / "work" if self.custom else self.data_dir / "jobs" / "work"

    @property
    def studio_home(self) -> Path:
        # A separate home in custom mode keeps the default-mode Studio dir untouched (no migration).
        return self.data_dir / ("studio-home" if self.custom else "studio")

    @property
    def studio_cache(self) -> Path:
        return self.root / "studio-cache"

    def check(self, *, write: bool = False) -> Path:
        """Return the root if usable; ``write=True`` additionally proves it is writable right now."""
        if not self.custom:
            self.root.mkdir(parents=True, exist_ok=True)
            return self.root
        raw = str(self.root)
        if not (PurePosixPath(raw).is_absolute() or PureWindowsPath(raw).is_absolute()) or ".." in self.root.parts:
            raise WorkdirError(f"working_directory muss ein absoluter Pfad ohne '..' sein: {raw}")
        if not self.root.is_dir():
            raise WorkdirError(
                f"Arbeitsverzeichnis {raw} ist nicht verfügbar (NAS nicht eingebunden?). Auftrag abgebrochen."
            )
        marker = self.root / MARKER
        if marker.is_symlink() or not marker.is_file():
            raise WorkdirError(
                f"Arbeitsverzeichnis {raw} enthält keine Datei {MARKER} - NAS-Freigabe nicht eingebunden "
                f"oder noch nicht eingerichtet (einmalig: touch {raw}/{MARKER}). Auftrag abgebrochen."
            )
        self._check_contents(raw)
        if write:
            probe = self.root / f"{WRITE_PROBE_PREFIX}{uuid.uuid4().hex}"
            try:
                with probe.open("xb") as handle:
                    handle.write(b"ok")
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as exc:
                raise WorkdirError(
                    f"Arbeitsverzeichnis {raw} ist nicht beschreibbar ({exc.strerror or type(exc).__name__}). "
                    "Auftrag abgebrochen."
                ) from exc
            finally:
                with contextlib.suppress(OSError):
                    probe.unlink(missing_ok=True)
        return self.root

    def _check_contents(self, raw: str) -> None:
        """Refuse a directory with foreign content, e.g. a share root mounted instead of its CarLearn folder."""
        try:
            names = [entry.name for entry in self.root.iterdir()]
        except OSError as exc:
            raise WorkdirError(
                f"Arbeitsverzeichnis {raw} ist nicht lesbar ({exc.strerror or type(exc).__name__}). "
                "Auftrag abgebrochen."
            ) from exc
        foreign = sorted(
            n
            for n in names
            if n not in OWN_ENTRIES and n not in SYSTEM_ENTRIES and not n.startswith(WRITE_PROBE_PREFIX)
        )
        if foreign:
            shown = ", ".join(foreign[:5]) + (" …" if len(foreign) > 5 else "")
            raise WorkdirError(
                f"Arbeitsverzeichnis {raw} enthält fremde Inhalte ({shown}). Ist die Freigabe-Wurzel statt des "
                "CarLearn-Unterordners eingehängt? Nur ein eigenes, leeres Verzeichnis verwenden. Auftrag abgebrochen."
            )

    def prepare_studio_home(self) -> Path:
        """Studio home in the data dir; in custom mode its caches are symlinks into the working directory."""
        home = self.studio_home
        home.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.custom:
            return home
        for name in STUDIO_CACHE_DIRS:
            target = self.studio_cache / name
            target.mkdir(parents=True, exist_ok=True)
            link = home / name
            if link.is_symlink():
                if link.readlink() == target:
                    continue
                link.unlink()
            elif link.exists():
                raise WorkdirError(f"{link} ist ein Verzeichnis statt eines Verweises ins Arbeitsverzeichnis.")
            link.symlink_to(target, target_is_directory=True)
        return home
