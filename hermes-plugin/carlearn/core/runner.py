"""Stand-alone build runner, executed by the *Studio* interpreter, never imported by Hermes.

Protocol (one JSON object per line):
  stdout → {"type": "progress", "stage", "progress", "message"}
           {"type": "llm", "id", "request": {"instructions", "input", "json_schema"}}
           {"type": "result", "package_path"}
           {"type": "error", "message"} or {"type": "error", "key", "params", "message"} (localised by Hermes)
  stdin  ← {"type": "llm_result", "id", "result": {...}} | {"type": "llm_result", "id", "error": "..."}

Anything the pipeline prints goes to stderr so it cannot corrupt the protocol stream.
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import itertools
import json
import signal
import sys
import threading
from pathlib import Path
from typing import Any, TextIO


def _emitter(stream: TextIO) -> Any:
    lock = threading.Lock()

    def emit(message: dict[str, Any]) -> None:
        with lock:
            stream.write(json.dumps(message, ensure_ascii=False) + "\n")
            stream.flush()

    return emit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--language", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--llm-bridge", action="store_true")
    parser.add_argument("--instructions", default="")
    parser.add_argument("--ui-language", default=None)
    parser.add_argument("--voice", choices=("male", "female"), default=None)
    args = parser.parse_args(argv)

    protocol = sys.stdout
    sys.stdout = sys.stderr
    emit = _emitter(protocol)
    cancel = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: cancel.set())

    try:
        try:
            pipeline = importlib.import_module("learnontheroad_studio.pipeline")
        except ModuleNotFoundError as exc:
            if exc.name != "learnontheroad_studio":
                raise
            # Existing installations can retain the legacy Studio sidecar.
            pipeline = importlib.import_module("carlearn_studio.pipeline")
    except ImportError as exc:
        emit(
            {
                "type": "error",
                "key": "build.studio_import",
                "params": {"detail": str(exc)},
                "message": f"learnontheroad_studio is not installed: {exc}",
            }
        )
        return 2

    def on_progress(event: Any) -> None:
        emit(
            {
                "type": "progress",
                "stage": str(getattr(event, "stage", "")),
                "progress": int(getattr(event, "progress", 0)),
                "message": str(getattr(event, "message", "")),
            }
        )

    kwargs: dict[str, Any] = {"progress": on_progress, "cancel": cancel}
    parameters = inspect.signature(pipeline.build_package).parameters
    if args.ui_language and "ui_language" in parameters:
        kwargs["ui_language"] = args.ui_language
    if args.llm_bridge:
        if "llm" not in parameters:
            message = "This Studio version does not support model_backend=hermes (no llm=)."
            emit({"type": "error", "key": "build.studio_no_llm", "params": {}, "message": message})
            return 2
        kwargs["llm"] = _llm_bridge(emit, sys.stdin)

    if args.instructions:
        if "instructions" not in inspect.signature(pipeline.build_package).parameters:
            message = "This Studio version does not support authoring notes."
            emit({"type": "error", "key": "build.studio_no_instructions", "params": {}, "message": message})
            return 2
        kwargs["instructions"] = args.instructions

    if args.voice:
        if "narrator" not in parameters:
            message = "This Studio version does not support choosing a voice."
            emit({"type": "error", "key": "build.studio_no_voice", "params": {}, "message": message})
            return 2
        kwargs["narrator"] = args.voice

    try:
        result = pipeline.build_package(args.url, args.language, Path(args.out), **kwargs)
    except Exception as exc:
        emit({"type": "error", "message": f"{type(exc).__name__}: {exc}"[:2000]})
        return 1
    emit({"type": "result", "package_path": str(result.package_path)})
    return 0


def _llm_bridge(emit: Any, stdin: TextIO) -> Any:
    counter = itertools.count(1)
    lock = threading.Lock()

    def llm(instructions: str, input: str, json_schema: dict[str, Any] | None = None) -> dict[str, Any]:  # noqa: A002
        with lock:
            request_id = next(counter)
            emit(
                {
                    "type": "llm",
                    "id": request_id,
                    "request": {"instructions": instructions, "input": input, "json_schema": json_schema},
                }
            )
            line = stdin.readline()
        if not line:
            raise RuntimeError("LLM bridge closed")
        reply = json.loads(line)
        if reply.get("id") != request_id:
            raise RuntimeError("LLM bridge: unexpected reply")
        if "error" in reply:
            raise RuntimeError(str(reply["error"]))
        result: dict[str, Any] = reply["result"]
        return result

    return llm


if __name__ == "__main__":
    sys.exit(main())
