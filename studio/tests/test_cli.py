from pathlib import Path

import pytest

from learnontheroad_studio import __version__
from learnontheroad_studio.allowlist import is_allowed_url
from learnontheroad_studio.cli import EXIT_USAGE, main
from learnontheroad_studio.pipeline import BuildResult

AB730 = "https://learn.microsoft.com/de-de/credentials/certifications/ai-business-professional/"


@pytest.mark.parametrize(
    "url",
    [AB730, "https://LEARN.microsoft.com./en-us/training/", "https://learn.microsoft.com:443/x"],
)
def test_allows_learn_https(url: str) -> None:
    assert is_allowed_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://learn.microsoft.com/",
        "https://learn.microsoft.com.evil.example/",
        "https://evil.example/?u=learn.microsoft.com",
        "https://user:pw@learn.microsoft.com/",
        "https://learn.microsoft.com:8443/",
        "https://learn.microsoft.com:99999/",
        "file:///etc/passwd",
        "",
    ],
)
def test_rejects_other_urls(url: str) -> None:
    assert not is_allowed_url(url)


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_build_rejects_disallowed_url() -> None:
    assert main(["build", "https://example.com/"]) == EXIT_USAGE


def test_build_uses_detected_language(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def build(url: str, language: str, out_dir: Path, **kwargs: object) -> BuildResult:
        assert url == AB730
        assert language == "de"
        assert kwargs["chapter_parallelism"] == 2
        assert kwargs["narrator"] is None
        path = out_dir / "course.clpkg"
        path.write_bytes(b"package")
        return BuildResult(path, "a" * 64, "Test", language, 1000, 1)

    monkeypatch.setattr("learnontheroad_studio.cli.build_package", build)
    output = tmp_path / "test.clpkg"
    assert main(["build", AB730, "-o", str(output)]) == 0
    assert output.read_bytes() == b"package"


def test_cli_passes_selected_parallelism(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def build(url: str, language: str, out_dir: Path, **kwargs: object) -> BuildResult:
        assert kwargs["chapter_parallelism"] == 5
        assert kwargs["narrator"] == "female"
        path = out_dir / "course.clpkg"
        path.write_bytes(b"package")
        return BuildResult(path, "a" * 64, "Test", language, 1000, 1)

    monkeypatch.setattr("learnontheroad_studio.cli.build_package", build)
    assert (
        main(["build", AB730, "--chapter-parallelism", "5", "--voice", "female", "-o", str(tmp_path / "test.clpkg")])
        == 0
    )
    with pytest.raises(SystemExit) as exc:
        main(["build", AB730, "--chapter-parallelism", "6"])
    assert exc.value.code == EXIT_USAGE


def test_serve_uses_local_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[tuple[str, int]] = []
    monkeypatch.setattr("learnontheroad_studio.cli.serve", lambda host, port: called.append((host, port)))
    assert main(["serve"]) == 0
    assert called == [("127.0.0.1", 8765)]


def test_selfcheck_reports_bundled_lexicon(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["selfcheck"]) == 0
    assert '"lexiconEntries": ' in capsys.readouterr().out


def test_selfcheck_fails_without_lexicon(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def missing(language: str = "de") -> dict[str, str]:
        raise FileNotFoundError(f"lexicon.{language}.yaml")

    monkeypatch.setattr("learnontheroad_studio.media._lexicon", missing)
    assert main(["--lang", "en", "selfcheck"]) == 1
    assert "lexicon unavailable" in capsys.readouterr().err
    assert main(["--lang", "de", "selfcheck"]) == 1
    assert "Lexikon nicht verfügbar" in capsys.readouterr().err


def test_selfcheck_covers_both_lexicons(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["selfcheck"]) == 0
    out = capsys.readouterr().out
    assert '"lexicons": {"de": ' in out
    assert '"en": ' in out


@pytest.mark.parametrize(
    ("argv", "env", "system", "expected"),
    [
        (["--lang", "en"], "de", "de", "error: URL not allowed"),
        ([], "en", "de", "error: URL not allowed"),
        ([], None, "English_United States", "error: URL not allowed"),
        ([], None, "de_DE", "Fehler: URL nicht erlaubt"),
        ([], None, None, "Fehler: URL nicht erlaubt"),
    ],
)
def test_cli_messages_follow_lang_env_then_os_locale(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    env: str | None,
    system: str | None,
    expected: str,
) -> None:
    if env is None:
        monkeypatch.delenv("CARLEARN_STUDIO_UI_LANGUAGE", raising=False)
    else:
        monkeypatch.setenv("CARLEARN_STUDIO_UI_LANGUAGE", env)
    monkeypatch.delenv("LANG", raising=False)
    monkeypatch.setattr("learnontheroad_studio.messages.locale.getlocale", lambda: (system, None))
    assert main([*argv, "build", "https://example.com/"]) == EXIT_USAGE
    assert expected in capsys.readouterr().err


@pytest.mark.parametrize(
    ("url", "flag", "expected"),
    [
        ("https://learn.microsoft.com/training/paths/x/", None, "en"),
        ("https://learn.microsoft.com/de-de/training/paths/x/", None, "de"),
        ("https://learn.microsoft.com/fr-fr/training/paths/x/", None, "en"),
        ("https://learn.microsoft.com/en-us/training/paths/x/", "de", "de"),
    ],
)
def test_course_language_defaults_to_source_page(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, url: str, flag: str | None, expected: str
) -> None:
    seen: list[str] = []

    def build(url: str, language: str, out_dir: Path, **kwargs: object) -> BuildResult:
        seen.append(language)
        path = out_dir / "course.clpkg"
        path.write_bytes(b"package")
        return BuildResult(path, "a" * 64, "Test", language, 1000, 1)

    monkeypatch.setattr("learnontheroad_studio.cli.build_package", build)
    args = ["build", url, "-o", str(tmp_path / "c.clpkg")] + (["--language", flag] if flag else [])
    assert main(args) == 0
    assert seen == [expected]


def test_build_and_retitle_pass_identity_overrides(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: dict[str, object] = {}

    def build(url: str, language: str, out_dir: Path, **kwargs: object) -> BuildResult:
        seen.update(kwargs)
        path = out_dir / "course.clpkg"
        path.write_bytes(b"package")
        return BuildResult(path, "a" * 64, "Test", language, 1000, 1)

    def retitle(path: Path, *, title: str | None = None, exam_code: str | None = None, **kwargs: object) -> BuildResult:
        seen.update(kwargs)
        return BuildResult(path, "b" * 64, title or "Alt", "de-DE", 1000, 1, exam_code=exam_code or None)

    monkeypatch.setattr("learnontheroad_studio.cli.build_package", build)
    monkeypatch.setattr("learnontheroad_studio.cli.retitle_package", retitle)
    output = tmp_path / "test.clpkg"
    assert main(["build", AB730, "-o", str(output), "--title", "Mein Kurs", "--exam-code", "AB-730"]) == 0
    assert (seen["title"], seen["exam_code"]) == ("Mein Kurs", "AB-730")
    assert main(["retitle", str(output)]) == EXIT_USAGE
    assert main(["retitle", str(output), "--title", "Neu", "--exam-code", "AB-730"]) == 0
    assert "AB-730 · Neu" in capsys.readouterr().out
    assert main(["retitle", str(output), "--source-url", "https://example.org/k"]) == 0
    assert seen["source_url"] == "https://example.org/k"
