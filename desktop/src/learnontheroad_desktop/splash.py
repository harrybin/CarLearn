"""Startup splash shown by the PyInstaller bootloader before Python loads; every call is a safe no-op elsewhere."""

import os
import threading
from collections.abc import Callable
from contextlib import suppress
from types import ModuleType

# Honoured by the PyInstaller bootloader: processes Studio spawns from its own EXE start without a splash.
SUPPRESS = "PYINSTALLER_SUPPRESS_SPLASH_SCREEN"


def _splash() -> ModuleType | None:
    try:
        import pyi_splash  # type: ignore[import-untyped, import-not-found, unused-ignore]  # only exists in a frozen build with a splash
    except Exception:  # noqa: BLE001  # not frozen, no splash or splash IPC unavailable
        return None
    try:
        return pyi_splash if pyi_splash.is_alive() else None
    except Exception:  # noqa: BLE001
        return None


def suppress_for_children() -> None:
    os.environ[SUPPRESS] = "1"


def status(text: str) -> None:
    splash = _splash()
    if splash is not None:
        # A cosmetic status must never break startup.
        with suppress(Exception):
            splash.update_text(text)


def close() -> None:
    splash = _splash()
    if splash is not None:
        with suppress(Exception):
            splash.close()


def launch_environment() -> dict[str, str]:
    """Environment for starting a new, user-visible Studio instance that should show its splash again."""
    return {name: value for name, value in os.environ.items() if name != SUPPRESS}


class StartupGate:
    """Decides exactly once whether the hidden main window becomes ready or startup times out.

    A window whose UI never reported "loaded" is never shown: on timeout the splash closes,
    the window is abandoned and the caller reports a startup error instead.
    """

    def __init__(self, show: Callable[[], object], abandon: Callable[[], object]) -> None:
        self._show = show
        self._abandon = abandon
        self._lock = threading.Lock()
        self._decided = False
        self.timed_out = False

    def _decide(self) -> bool:
        with self._lock:
            if self._decided:
                return False
            self._decided = True
            return True

    def ready(self) -> None:
        if not self._decide():
            return
        try:
            self._show()
        finally:
            close()

    def timeout(self) -> None:
        if not self._decide():
            return
        self.timed_out = True
        close()
        self._abandon()
