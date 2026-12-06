import pytest

from carlearn_studio import __version__
from carlearn_studio.allowlist import is_allowed_url
from carlearn_studio.cli import EXIT_NOT_IMPLEMENTED, EXIT_USAGE, main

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


def test_build_and_serve_are_stubs() -> None:
    assert main(["build", AB730]) == EXIT_NOT_IMPLEMENTED
    assert main(["serve"]) == EXIT_NOT_IMPLEMENTED
