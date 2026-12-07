from pathlib import Path

import pytest

from carlearn_studio import __version__
from carlearn_studio.allowlist import is_allowed_url
from carlearn_studio.cli import EXIT_USAGE, main
from carlearn_studio.pipeline import BuildResult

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
        path = out_dir / "course.clpkg"
        path.write_bytes(b"package")
        return BuildResult(path, "a" * 64, "Test", language, 1000, 1)

    monkeypatch.setattr("carlearn_studio.cli.build_package", build)
    output = tmp_path / "test.clpkg"
    assert main(["build", AB730, "-o", str(output)]) == 0
    assert output.read_bytes() == b"package"


def test_serve_uses_local_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[tuple[str, int]] = []
    monkeypatch.setattr("carlearn_studio.cli.serve", lambda host, port: called.append((host, port)))
    assert main(["serve"]) == 0
    assert called == [("127.0.0.1", 8765)]


def test_selfcheck_reports_bundled_lexicon(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["selfcheck"]) == 0
    assert '"lexiconEntries": ' in capsys.readouterr().out


def test_selfcheck_fails_without_lexicon(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def missing() -> dict[str, str]:
        raise FileNotFoundError("lexicon.de.yaml")

    monkeypatch.setattr("carlearn_studio.media._lexicon", missing)
    assert main(["selfcheck"]) == 1
    assert "lexicon unavailable" in capsys.readouterr().err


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

    monkeypatch.setattr("carlearn_studio.cli.build_package", build)
    monkeypatch.setattr("carlearn_studio.cli.retitle_package", retitle)
    output = tmp_path / "test.clpkg"
    assert main(["build", AB730, "-o", str(output), "--title", "Mein Kurs", "--exam-code", "AB-730"]) == 0
    assert (seen["title"], seen["exam_code"]) == ("Mein Kurs", "AB-730")
    assert main(["retitle", str(output)]) == EXIT_USAGE
    assert main(["retitle", str(output), "--title", "Neu", "--exam-code", "AB-730"]) == 0
    assert "AB-730 · Neu" in capsys.readouterr().out
    assert main(["retitle", str(output), "--source-url", "https://example.org/k"]) == 0
    assert seen["source_url"] == "https://example.org/k"
