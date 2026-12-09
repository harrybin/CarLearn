from __future__ import annotations

import json
import sys
import textwrap
import threading
import zipfile
from pathlib import Path
from typing import Any

import pytest

from carlearn.core.builder import (
    BuildCancelledError,
    BuildError,
    ProgressUpdate,
    SubprocessBuilder,
    default_studio_python,
    redact,
)
from carlearn.core.i18n import render

FAKE_PIPELINE = textwrap.dedent(
    """
    import time
    import json
    import zipfile
    from dataclasses import dataclass
    from pathlib import Path


    @dataclass
    class Event:
        stage: str
        progress: int
        message: str


    @dataclass
    class Result:
        package_path: Path


    def build_package(url, language, out_dir, *, progress=None, cancel=None, llm=None, instructions=None):
        print("noise on stdout must not break the protocol")
        if instructions:
            progress(Event("notes", 5, instructions))
        progress(Event("crawl", 20, "Seiten laden"))
        if "fail" in url:
            raise RuntimeError("Token ghp_abcdefghijklmnopqrstuvwxyz0123 abgelehnt")
        if "noauth" in url:
            raise RuntimeError("Copilot authentication failed: Not authenticated")
        if "slow" in url:
            for _ in range(200):
                if cancel.is_set():
                    raise RuntimeError("cancelled")
                time.sleep(0.05)
        if "escape" in url:
            return Result(Path(out_dir).parent / "elsewhere.clpkg")
        if llm is not None:
            answer = llm("Fasse zusammen", "Text", {"type": "object"})
            progress(Event("llm", 50, str(answer["parsed"]["ok"])))
        out = Path(out_dir) / "course.clpkg"
        with zipfile.ZipFile(out, "w") as archive:
            archive.writestr("manifest.json", json.dumps({
                "chapters": [{
                    "sourceUrl": url,
                    "segments": [{"sourceUrl": url + "/unit", "startMs": 0, "endMs": 1000}]
                }]
            }))
        return Result(out)
    """
)


@pytest.fixture
def studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    package = tmp_path / "site" / "learnontheroad_studio"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "pipeline.py").write_text(FAKE_PIPELINE, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "site"))
    return tmp_path


def _build(
    builder: SubprocessBuilder, url: str, out: Path, cancel: threading.Event | None = None
) -> tuple[Path, list[ProgressUpdate]]:
    updates: list[ProgressUpdate] = []
    path = builder.build(url, "de", out, updates.append, cancel or threading.Event())
    return path, updates


def _builder(**kwargs: Any) -> SubprocessBuilder:
    return SubprocessBuilder(
        python=sys.executable, timeout_seconds=60, extra_env=("PYTHONPATH", "SYSTEMROOT"), **kwargs
    )


def test_successful_build(studio: Path) -> None:
    path, updates = _build(_builder(), "https://learn.microsoft.com/de-de/x", studio / "out")
    assert path == (studio / "out" / "course.clpkg").resolve()
    assert updates == [ProgressUpdate("crawl", 20, "Seiten laden")]
    assert "noise" in (studio / "out" / "build.log").read_text(encoding="utf-8")
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    assert manifest["chapters"][0]["sourceUrl"] == "https://learn.microsoft.com/de-de/x"
    assert manifest["chapters"][0]["segments"][0]["sourceUrl"] == "https://learn.microsoft.com/de-de/x/unit"


def test_instructions_are_passed_to_studio(studio: Path) -> None:
    updates: list[ProgressUpdate] = []
    _builder().build(
        "https://learn.microsoft.com/de-de/x",
        "de",
        studio / "out",
        updates.append,
        threading.Event(),
        instructions="Fokus auf Prüfungsfragen",
    )
    assert updates[0] == ProgressUpdate("notes", 5, "Fokus auf Prüfungsfragen")


def test_llm_bridge_roundtrip(studio: Path) -> None:
    requests: list[dict[str, Any]] = []

    def llm(request: dict[str, Any]) -> dict[str, Any]:
        requests.append(request)
        return {"text": "{}", "parsed": {"ok": "ja"}}

    _path, updates = _build(_builder(llm=llm), "https://learn.microsoft.com/de-de/x", studio / "out")
    assert requests == [{"instructions": "Fasse zusammen", "input": "Text", "json_schema": {"type": "object"}}]
    assert updates[-1] == ProgressUpdate("llm", 50, "ja")


def test_llm_bridge_error_is_reported(studio: Path) -> None:
    def llm(_request: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("provider down")

    with pytest.raises(BuildError, match="provider down"):
        _build(_builder(llm=llm), "https://learn.microsoft.com/de-de/x", studio / "out")


def test_pipeline_error_is_redacted(studio: Path) -> None:
    with pytest.raises(BuildError) as info:
        _build(_builder(), "https://learn.microsoft.com/fail", studio / "out")
    assert "ghp_" not in str(info.value)
    assert "***" in str(info.value)


def test_copilot_auth_failure_points_to_token_secret(studio: Path) -> None:
    with pytest.raises(BuildError, match="CARLEARN_COPILOT_TOKEN"):
        _build(_builder(), "https://learn.microsoft.com/noauth", studio / "out")


def test_result_outside_out_dir_is_rejected(studio: Path) -> None:
    with pytest.raises(BuildError, match="Paketpfad"):
        _build(_builder(), "https://learn.microsoft.com/escape", studio / "out")


def test_cancel_and_timeout(studio: Path) -> None:
    cancel = threading.Event()
    threading.Timer(0.5, cancel.set).start()
    with pytest.raises(BuildCancelledError):
        _build(_builder(), "https://learn.microsoft.com/slow", studio / "c", cancel)
    slow = SubprocessBuilder(python=sys.executable, timeout_seconds=0.5, extra_env=("PYTHONPATH", "SYSTEMROOT"))
    with pytest.raises(BuildError, match="Zeitlimit"):
        _build(slow, "https://learn.microsoft.com/slow", studio / "t")


def test_missing_studio(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="nicht installiert"):
        SubprocessBuilder(python=None, timeout_seconds=1).build("u", "de", tmp_path, lambda _u: None, threading.Event())
    with pytest.raises(BuildError, match="learnontheroad_studio ist nicht installiert"):
        _build(SubprocessBuilder(python=sys.executable, timeout_seconds=30), "https://x", tmp_path / "o")


def test_hermes_backend_requires_llm_parameter(studio: Path) -> None:
    pipeline = studio / "site" / "learnontheroad_studio" / "pipeline.py"
    pipeline.write_text(FAKE_PIPELINE.replace(", llm=None", ""), encoding="utf-8")
    with pytest.raises(BuildError, match="model_backend=hermes"):
        _build(_builder(llm=lambda r: r), "https://learn.microsoft.com/x", studio / "out")


def test_environment_is_minimal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "leak")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy")
    secrets = {"COPILOT_GITHUB_TOKEN": "token-value", "EMPTY": ""}
    env = SubprocessBuilder("py", 1, secrets=secrets, extra_env=("HTTPS_PROXY",)).environment()
    assert "OPENAI_API_KEY" not in env
    assert env["HTTPS_PROXY"] == "http://proxy"
    assert env["COPILOT_GITHUB_TOKEN"] == "token-value"
    assert "EMPTY" not in env


def test_redact_and_default_python() -> None:
    assert redact("x github_pat_ABCDEFGHIJKLMNOPQRSTUV_123 Bearer abc.def") == "x *** ***"
    found = default_studio_python()
    assert found is None or Path(found).exists()


def test_ui_language_reaches_pipeline(studio: Path) -> None:
    pipeline = studio / "site" / "learnontheroad_studio" / "pipeline.py"
    pipeline.write_text(
        FAKE_PIPELINE.replace("instructions=None):", "instructions=None, ui_language=None):").replace(
            'progress(Event("crawl", 20, "Seiten laden"))',
            "import os; env = os.environ.get('CARLEARN_STUDIO_UI_LANGUAGE'); "
            'progress(Event("crawl", 20, f"{ui_language}/{env}"))',
        ),
        encoding="utf-8",
    )
    updates: list[ProgressUpdate] = []
    _builder().build(
        "https://learn.microsoft.com/x", "de", studio / "out", updates.append, threading.Event(), ui_language="en"
    )
    assert updates[0].message == "en/en"


def test_voice_reaches_pipeline_and_old_studio_refuses_it(studio: Path) -> None:
    with pytest.raises(BuildError) as info:
        _builder().build(
            "https://learn.microsoft.com/x", "de", studio / "out", lambda _u: None, threading.Event(), voice="female"
        )
    assert render(info.value, "en") == "This Studio version does not support voice selection."
    pipeline = studio / "site" / "learnontheroad_studio" / "pipeline.py"
    pipeline.write_text(
        FAKE_PIPELINE.replace("instructions=None):", "instructions=None, voice=None):").replace(
            'progress(Event("crawl", 20, "Seiten laden"))', 'progress(Event("crawl", 20, str(voice)))'
        ),
        encoding="utf-8",
    )
    updates: list[ProgressUpdate] = []
    _builder().build(
        "https://learn.microsoft.com/x", "de", studio / "out", updates.append, threading.Event(), voice="female"
    )
    assert updates[0].message == "female"


def test_build_errors_render_in_english(studio: Path) -> None:
    with pytest.raises(BuildError) as info:
        _build(_builder(), "https://learn.microsoft.com/escape", studio / "out")
    assert render(info.value, "en") == "The pipeline did not return a valid package path."


def test_legacy_studio_installation_still_builds(studio: Path) -> None:
    (studio / "site" / "learnontheroad_studio").rename(studio / "site" / "carlearn_studio")
    path, _updates = _build(_builder(), "https://learn.microsoft.com/x", studio / "out")
    assert path.is_file()
    with pytest.raises(BuildError, match="\\*\\*\\*"):
        _build(_builder(), "https://learn.microsoft.com/fail", studio / "failed")
    retry, _updates = _build(_builder(), "https://learn.microsoft.com/x", studio / "retry")
    assert retry.is_file()


def test_broken_new_studio_dependency_does_not_silently_run_legacy(studio: Path) -> None:
    package = studio / "site" / "learnontheroad_studio"
    legacy = studio / "site" / "carlearn_studio"
    legacy.mkdir()
    (legacy / "__init__.py").write_text("", encoding="utf-8")
    (legacy / "pipeline.py").write_text(FAKE_PIPELINE, encoding="utf-8")
    (package / "pipeline.py").write_text(
        'raise ModuleNotFoundError("missing dependency", name="missing_dependency")', encoding="utf-8"
    )
    with pytest.raises(BuildError, match="missing dependency"):
        _build(_builder(), "https://learn.microsoft.com/x", studio / "out")


@pytest.mark.parametrize("legacy_only", [False, True])
def test_default_python_prefers_new_tool_but_accepts_existing_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, legacy_only: bool
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    tools = tmp_path / ".local/share/uv/tools"
    old = tools / "carlearn-studio/bin/python"
    old.parent.mkdir(parents=True)
    old.touch()
    new = tools / "learnontheroad-studio/bin/python"
    if not legacy_only:
        new.parent.mkdir(parents=True)
        new.touch()
    assert default_studio_python() == str(old if legacy_only else new)
