"""Runs the Studio pipeline in its own interpreter (uv venv on the data volume) via ``runner.py``.

Why a subprocess: Hermes' venv is sealed, Studio needs Python 3.12 plus heavy native deps
(sherpa-onnx, lameenc, Copilot SDK), a crash must not take the gateway down, and the child
gets a minimal environment instead of every Hermes secret.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .i18n import DEFAULT_UI_LANGUAGE, LocalizedError

RUNNER = Path(__file__).with_name("runner.py")
COPILOT_TOKEN_ENV = "COPILOT_GITHUB_TOKEN"  # noqa: S105 - env var name, not a secret
_BASE_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TZ", "TMPDIR", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME")
UI_LANGUAGE_ENV = "CARLEARN_STUDIO_UI_LANGUAGE"
# Errors the runner reports by key (it runs in Studio's interpreter and cannot import the catalog).
RUNNER_ERROR_KEYS: dict[str, tuple[str, ...]] = {
    "build.studio_import": ("detail",),
    "build.studio_no_llm": (),
    "build.studio_no_voice": (),
}
_TOKEN_RE = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|Bearer\s+\S+)")


@dataclass(frozen=True)
class ProgressUpdate:
    stage: str
    progress: int
    message: str


class BuildError(LocalizedError, RuntimeError):
    pass


class BuildCancelledError(BuildError):
    pass


LlmHandler = Callable[[dict[str, Any]], dict[str, Any]]


class Builder(Protocol):
    def build(
        self,
        url: str,
        language: str,
        out_dir: Path,
        progress: Callable[[ProgressUpdate], None],
        cancel: threading.Event,
        *,
        ui_language: str = DEFAULT_UI_LANGUAGE,
    ) -> Path:
        """Build a package. Implementations may also accept ``instructions=`` and ``voice=`` (male/female)."""
        ...


def redact(text: str) -> str:
    return _TOKEN_RE.sub("***", text)


def default_studio_python() -> str | None:
    """Prefer LearnOnTheRoad Studio, retaining existing sidecar installations."""
    candidates = [
        Path.home() / ".local/share/uv/tools/learnontheroad-studio/bin/python",
        Path.home() / ".local/share/uv/tools/learnontheroad-studio/Scripts/python.exe",
        Path.home() / ".local/share/uv/tools/carlearn-studio/bin/python",
        Path.home() / ".local/share/uv/tools/carlearn-studio/Scripts/python.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    if any(importlib.util.find_spec(name) is not None for name in ("learnontheroad_studio", "carlearn_studio")):
        return sys.executable
    return None


class SubprocessBuilder:
    def __init__(
        self,
        python: str | None,
        timeout_seconds: float,
        secrets: dict[str, str] | None = None,
        extra_env: tuple[str, ...] = (),
        llm: LlmHandler | None = None,
        runner: Path = RUNNER,
        studio_home: Path | None = None,
        temp_in_workdir: bool = False,
    ) -> None:
        self.python = python
        self.timeout_seconds = timeout_seconds
        self.secrets = dict(secrets or {})
        self.extra_env = extra_env
        self.llm = llm
        self.runner = runner
        self.studio_home = studio_home
        self.temp_in_workdir = temp_in_workdir

    def environment(self, tmp_dir: Path | None = None, ui_language: str = DEFAULT_UI_LANGUAGE) -> dict[str, str]:
        env = {k: os.environ[k] for k in (*_BASE_ENV, *self.extra_env) if k in os.environ}
        env.update({k: v for k, v in self.secrets.items() if v})
        # Language of Studio's progress messages (older Studio versions only read the variable).
        env[UI_LANGUAGE_ENV] = ui_language
        if self.studio_home is not None:
            # Studio keeps its draft cache and Piper voices here, so they survive container rebuilds.
            env["CARLEARN_STUDIO_HOME"] = str(self.studio_home)
        if tmp_dir is not None:
            # Keeps hidden temp files of Studio, httpx, sherpa-onnx and the Copilot CLI in the work dir.
            for name in ("TMPDIR", "TEMP", "TMP"):
                env[name] = str(tmp_dir)
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def build(
        self,
        url: str,
        language: str,
        out_dir: Path,
        progress: Callable[[ProgressUpdate], None],
        cancel: threading.Event,
        *,
        instructions: str = "",
        voice: str = "",
        ui_language: str = DEFAULT_UI_LANGUAGE,
    ) -> Path:
        if not self.python:
            raise BuildError.of("build.studio_missing")
        command = [self.python, str(self.runner), "--url", url, "--language", language, "--out", str(out_dir)]
        command += ["--ui-language", ui_language]
        if self.llm is not None:
            command.append("--llm-bridge")
        if instructions:
            command += ["--instructions", instructions]
        if voice:
            command += ["--voice", voice]
        out_dir.mkdir(parents=True, exist_ok=True)
        tmp_dir = None
        if self.temp_in_workdir:
            tmp_dir = out_dir.parent / "tmp"
            tmp_dir.mkdir(parents=True, exist_ok=True)
        log_path = out_dir / "build.log"
        with log_path.open("w", encoding="utf-8", errors="replace") as log:
            process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
                env=self.environment(tmp_dir, ui_language),
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(out_dir),
            )
            timed_out = threading.Event()
            watchdog = threading.Thread(target=self._watch, args=(process, cancel, timed_out), daemon=True)
            watchdog.start()
            result, error = self._pump(process, progress)
            process.wait()
        if cancel.is_set():
            raise BuildCancelledError.of("job.cancelled")
        if timed_out.is_set():
            raise BuildError.of("build.timeout", minutes=int(self.timeout_seconds // 60))
        if isinstance(error, BuildError):
            raise error
        if error or result is None or process.returncode != 0:
            detail = redact(error or _tail(log_path))[:1000]
            if not detail:
                raise BuildError.of("build.exit_code", code=process.returncode)
            if "Copilot authentication failed" in detail:
                raise BuildError.of("build.copilot_auth", detail=detail)
            raise BuildError.of("build.detail", detail=detail)
        package = Path(result)
        if not package.is_absolute():
            package = out_dir / package
        package = package.resolve()
        if out_dir.resolve() not in package.parents or not package.is_file():
            raise BuildError.of("build.bad_result")
        return package

    def _watch(self, process: subprocess.Popen[str], cancel: threading.Event, timed_out: threading.Event) -> None:
        deadline = time.monotonic() + self.timeout_seconds
        while process.poll() is None:
            if cancel.is_set() or time.monotonic() > deadline:
                if not cancel.is_set():
                    timed_out.set()
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                return
            time.sleep(0.5)

    def _pump(
        self, process: subprocess.Popen[str], progress: Callable[[ProgressUpdate], None]
    ) -> tuple[str | None, str | BuildError | None]:
        assert process.stdout is not None  # noqa: S101 - Popen contract
        result: str | None = None
        error: str | BuildError | None = None
        for line in process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue
            kind = message.get("type")
            if kind == "progress":
                with contextlib.suppress(Exception):
                    progress(
                        ProgressUpdate(
                            stage=str(message.get("stage", ""))[:64],
                            progress=max(0, min(100, int(message.get("progress", 0)))),
                            message=redact(str(message.get("message", "")))[:300],
                        )
                    )
            elif kind == "llm":
                self._answer_llm(process, message)
            elif kind == "result":
                result = str(message.get("package_path", ""))
            elif kind == "error":
                error = _runner_error(message)
        return result, error

    def _answer_llm(self, process: subprocess.Popen[str], message: dict[str, Any]) -> None:
        reply: dict[str, Any] = {"type": "llm_result", "id": message.get("id")}
        try:
            if self.llm is None:
                raise BuildError("No LLM bridge configured.")
            request = message.get("request")
            if not isinstance(request, dict):
                raise BuildError("Invalid LLM request.")
            reply["result"] = self.llm(request)
        except Exception as exc:
            reply["error"] = redact(str(exc))[:500]
        if process.stdin is not None:
            with contextlib.suppress(OSError):
                process.stdin.write(json.dumps(reply) + "\n")
                process.stdin.flush()


def _runner_error(message: dict[str, Any]) -> str | BuildError:
    key = message.get("key")
    names = RUNNER_ERROR_KEYS.get(key) if isinstance(key, str) else None
    if names is not None and isinstance(key, str):
        params = message.get("params")
        params = params if isinstance(params, dict) else {}
        return BuildError.of(key, **{name: redact(str(params.get(name, "")))[:500] for name in names})
    text = message.get("message")
    return str(text) if text else BuildError.of("build.unknown")


def _tail(path: Path, lines: int = 5) -> str:
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            return " | ".join(line.strip() for line in deque(handle, maxlen=lines) if line.strip())
    except OSError:
        return ""
