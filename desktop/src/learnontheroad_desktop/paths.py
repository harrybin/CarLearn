"""Lightweight paths shared by startup code that must not import the Studio pipeline."""

import os
from pathlib import Path


def desktop_home() -> Path:
    configured = os.environ.get("CARLEARN_DESKTOP_HOME")
    if configured:
        return Path(configured)
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CarLearnStudio"
