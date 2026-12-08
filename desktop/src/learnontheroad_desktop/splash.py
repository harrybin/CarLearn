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


def reveal_once(show: Callable[[], object]) -> Callable[[], None]:
    """Show the main window and close the splash exactly once, from whichever event fires first."""
    lock = threading.Lock()
    done = False

    def reveal() -> None:
        nonlocal done
        with lock:
            if done:
                return
            done = True
        try:
            show()
        finally:
            close()

    return reveal
