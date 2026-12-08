"""Isolated pipeline worker. stdout is a small, secret-free JSON event stream."""

import asyncio
import contextlib
import importlib
import inspect
import json
import os
import re
import sys
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any, TextIO

from learnontheroad_desktop.credentials import read_token
from learnontheroad_desktop.i18n import set_language, tr


def safe_message(message: str, secret: str | None = None) -> str:
    if secret:
        message = message.replace(secret, "[redacted]")
    message = re.sub(r"(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]+", "[redacted]", message)
    message = re.sub(r"(?i)(?:bearer\s+|token[=:]\s*)[^\s&,\"']+", "[redacted]", message)
    return message[:1000]


def result_event(result: Any) -> dict[str, object]:
    return {
        "kind": "result",
        "title": result.title,
        "examCode": getattr(result, "exam_code", None) or "",
        "officialTitle": getattr(result, "official_title", None) or "",
        "language": result.language,
        "sha256": result.sha256,
        "durationMs": result.duration_ms,
        "chapterCount": result.chapter_count,
        "originalUrl": getattr(result, "original_url", None) or "",
        "authoringNotes": getattr(result, "authoring_notes", None) or "",
        "voice": getattr(result, "voice", None) or "",
    }


def emit_line(output: TextIO, event: dict[str, object]) -> None:
    output.write(json.dumps(event, ensure_ascii=True) + "\n")
    output.flush()


def studio_pipeline() -> Any:
    """Bound dynamically so the desktop stays importable against Studio builds without identity support."""
    return importlib.import_module("learnontheroad_studio.pipeline")


def supported(function: Any, values: dict[str, Any]) -> dict[str, Any]:
    """Pass optional arguments only to Studio builds that know them."""
    parameters = inspect.signature(function).parameters
    if any(parameter.kind is inspect.Parameter.VAR_KEYWORD for parameter in parameters.values()):
        return dict(values)
    return {key: value for key, value in values.items() if key in parameters}


def run_identity_task(task: str, directory: Path | None) -> int:
    """Detect or rewrite a course's official title and exam code. Input is one JSON object on stdin."""
    output: TextIO = sys.stdout
    try:
        request = json.loads(sys.stdin.readline() or "{}")
        with contextlib.redirect_stdout(sys.stderr):
            if task == "detect":
                identity = studio_pipeline().detect_course_identity(request["url"], request["language"])
                event: dict[str, object] = {
                    "kind": "identity",
                    "examCode": identity.exam_code or "",
                    "officialTitle": identity.official_title,
                }
            elif task == "retitle" and directory is not None:
                retitle = studio_pipeline().retitle_package
                extra = supported(retitle, {"source_url": request["sourceUrl"]} if request.get("sourceUrl") else {})
                event = result_event(
                    retitle(
                        directory / "course.clpkg",
                        title=request.get("title"),
                        exam_code=request.get("examCode"),
                        **extra,
                    )
                )
            else:
                raise ValueError("Unknown identity task")
        emit_line(output, event)
        return 0
    except Exception as error:
        emit_line(output, {"kind": "error", "message": safe_message(f"{type(error).__name__}: {error}")})
        return 1


def run_worker(directory: Path | None, *, auth_only: bool = False) -> int:
    from copilot import CopilotClient
    from learnontheroad_studio.pipeline import ProgressEvent, build_package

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
            ui_language = set_language(request.get("uiLanguage"))
            emit(
                {
                    "kind": "progress",
                    "stage": "start",
                    "progress": 0,
                    "completed": 0,
                    "total": 0,
                    "message": tr("worker.loading"),
                }
            )
            threading.Thread(target=listen, daemon=True).start()

            def progress(event: ProgressEvent) -> None:
                data = asdict(event)
                data["message"] = safe_message(event.message, secret)
                emit({"kind": "progress", **data})

            # Overrides are passed only when set; absent means "use the detected identity".
            overrides = {
                key: request[name]
                for name, key in (
                    ("title", "title"),
                    ("examCode", "exam_code"),
                    ("instructions", "instructions"),
                    ("chapterParallelism", "chapter_parallelism"),
                    ("voice", "voice"),
                )
                if name in request
            }
            if "instructions" in overrides and "instructions" not in supported(build_package, overrides):
                raise ValueError(tr("worker.notesUnsupported"))
            if "chapter_parallelism" in overrides and "chapter_parallelism" not in supported(build_package, overrides):
                raise ValueError(tr("worker.parallelismUnsupported"))
            if "voice" in overrides and "voice" not in supported(build_package, overrides):
                raise ValueError(tr("worker.voiceUnsupported"))
            result = build_package(
                request["url"],
                request["language"],
                directory,
                progress=progress,
                cancel=cancel,
                ui_language=ui_language,
                **overrides,
            )
            emit(result_event(result))
        return 0
    except Exception as error:
        # This is the worker boundary. Errors become explicit failed jobs, never empty success results.
        emit({"kind": "error", "message": safe_message(f"{type(error).__name__}: {error}", secret)})
        return 1
    finally:
        monitor_stop.set()
