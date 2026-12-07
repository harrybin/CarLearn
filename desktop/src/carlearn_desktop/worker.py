"""Isolated pipeline worker. stdout is a small, secret-free JSON event stream."""

import asyncio
import contextlib
import json
import os
import re
import sys
import threading
from dataclasses import asdict
from pathlib import Path
from typing import TextIO

from carlearn_desktop.credentials import read_token


def safe_message(message: str, secret: str | None = None) -> str:
    if secret:
        message = message.replace(secret, "[redacted]")
    message = re.sub(r"(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]+", "[redacted]", message)
    message = re.sub(r"(?i)(?:bearer\s+|token[=:]\s*)[^\s&,\"']+", "[redacted]", message)
    return message[:1000]


def run_worker(directory: Path | None, *, auth_only: bool = False) -> int:
    from carlearn_studio.pipeline import ProgressEvent, build_package
    from copilot import CopilotClient

    output: TextIO = sys.stdout
    secret: str | None = None

    def emit(event: dict[str, object]) -> None:
        output.write(json.dumps(event, ensure_ascii=True) + "\n")
        output.flush()

    cancel = threading.Event()
    monitor_stop = threading.Event()

    def listen() -> None:
        if directory is not None:
            while not monitor_stop.wait(0.25):
                if (directory / "cancel.request").exists():
                    cancel.set()
                    return

    try:
        secret = read_token()
        if secret:
            os.environ["COPILOT_GITHUB_TOKEN"] = secret

        async def auth() -> bool:
            async with CopilotClient() as client:
                status = await client.get_auth_status()
                return bool(status.isAuthenticated)

        # SDK/native libraries must not write arbitrary output into the IPC stream.
        with contextlib.redirect_stdout(sys.stderr):
            if auth_only:
                authenticated = asyncio.run(auth())
                emit({"kind": "auth", "authenticated": authenticated, "storedToken": secret is not None})
                return 0
            if directory is None:
                raise ValueError("Build directory required")
            request = json.loads((directory / "request.json").read_text(encoding="utf-8"))
            emit(
                {
                    "kind": "progress",
                    "stage": "start",
                    "progress": 0,
                    "completed": 0,
                    "total": 0,
                    "message": "Studio-Bibliotheken werden geladen …",
                }
            )
            threading.Thread(target=listen, daemon=True).start()

            def progress(event: ProgressEvent) -> None:
                data = asdict(event)
                data["message"] = safe_message(event.message, secret)
                emit({"kind": "progress", **data})

            result = build_package(
                request["url"], request["language"], directory, progress=progress, cancel=cancel, ui_language="de"
            )
            emit(
                {
                    "kind": "result",
                    "title": result.title,
                    "language": result.language,
                    "sha256": result.sha256,
                    "durationMs": result.duration_ms,
                    "chapterCount": result.chapter_count,
                }
            )
        return 0
    except Exception as error:
        # This is the worker boundary. Errors become explicit failed jobs, never empty success results.
        emit({"kind": "error", "message": safe_message(f"{type(error).__name__}: {error}", secret)})
        return 1
    finally:
        monitor_stop.set()
