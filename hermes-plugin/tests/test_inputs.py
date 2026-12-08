from __future__ import annotations

import pytest

from carlearn.core.i18n import MESSAGES, render, resolve_ui_language, t
from carlearn.core.language import ASK_LANGUAGE_MESSAGE, LanguageError, detect_language, resolve_language
from carlearn.core.settings import Settings
from carlearn.core.urls import UrlRejectedError, validate_source_url

HOSTS = ("learn.microsoft.com",)


@pytest.mark.parametrize(
    "url",
    [
        "http://learn.microsoft.com/de-de/training/",
        "https://user:pw@learn.microsoft.com/",
        "https://learn.microsoft.com:8443/",
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://2130706433/",
        "https://learn.microsoft.com.evil.example/",
        "https://evil.example/?u=https://learn.microsoft.com",
        "https://learn.microsoft.com/a b",
        "",
        "javascript:alert(1)",
        "https://learn.microsoft.com:99999/",
    ],
)
def test_rejects_unsafe_urls(url: str) -> None:
    with pytest.raises(UrlRejectedError):
        validate_source_url(url, HOSTS)


def test_normalises_allowed_url() -> None:
    result = validate_source_url("https://Learn.Microsoft.com./de-de/training/x?tabs=a#frag", HOSTS)
    assert result == "https://learn.microsoft.com/de-de/training/x?tabs=a"


def test_subdomain_wildcard() -> None:
    assert validate_source_url("https://docs.example.org/x", (".example.org",)) == "https://docs.example.org/x"
    with pytest.raises(UrlRejectedError):
        validate_source_url("https://example.org/x", (".example.org",))


def test_language_detection_and_resolution() -> None:
    assert detect_language("https://learn.microsoft.com/de-de/training/") == "de"
    assert detect_language("https://learn.microsoft.com/training/") is None
    assert resolve_language("https://learn.microsoft.com/en-us/x", None) == "en"
    assert resolve_language("https://learn.microsoft.com/en-us/x", "Deutsch") == "de"
    assert resolve_language("https://learn.microsoft.com/x", "de_DE") == "de"


def test_missing_language_asks_user() -> None:
    with pytest.raises(LanguageError) as info:
        resolve_language("https://learn.microsoft.com/training/", "  ")
    assert str(info.value) == ASK_LANGUAGE_MESSAGE


def test_unsupported_url_language_asks_user() -> None:
    with pytest.raises(LanguageError, match="'fr'"):
        resolve_language("https://learn.microsoft.com/fr-fr/training/", None)
    with pytest.raises(LanguageError, match="nicht unterstützt"):
        resolve_language("https://learn.microsoft.com/de-de/", "klingonisch")


def test_settings_are_clamped_and_parsed() -> None:
    settings = Settings.from_mapping(
        {
            "allowed_hosts": "learn.microsoft.com, Docs.Example.org.",
            "quota_mb": "5",
            "max_concurrent_jobs": 99,
            "job_timeout_minutes": "abc",
            "model_backend": "openai",
            "extra_env": ["HTTPS_PROXY", 3],
        }
    )
    assert settings.allowed_hosts == ("learn.microsoft.com", "docs.example.org")
    assert settings.quota_mb == 100
    assert settings.max_concurrent_jobs == 4
    assert settings.job_timeout_minutes == 90
    assert settings.model_backend == "copilot-sdk"
    assert settings.extra_env == ("HTTPS_PROXY",)
    assert Settings.from_mapping({"allowed_hosts": []}).allowed_hosts == ("learn.microsoft.com",)
    assert Settings.from_mapping(None).max_package_bytes == 500 * 1024 * 1024


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "de"),
        ("", "de"),
        ("en", "en"),
        ("EN-us", "en"),
        ("en-GB,en;q=0.9,de;q=0.8", "en"),
        ("de-DE,de;q=0.9", "de"),
        ("fr-FR", "de"),
    ],
)
def test_resolve_ui_language(value: str | None, expected: str) -> None:
    assert resolve_ui_language(value) == expected
    assert resolve_ui_language(None, "en") == "en"
    assert resolve_ui_language("fr", "xx") == "de"


def test_localized_errors_render_in_both_languages() -> None:
    error = UrlRejectedError.of("url.host_not_allowed", host="evil.example", allowed="learn.microsoft.com")
    assert "nicht freigegeben" in str(error)
    assert render(error, "en") == "Source evil.example is not allowed. Allowed: learn.microsoft.com."
    assert render(ValueError("plain"), "en") == "plain"
    assert t("job.done", "en") == "Available in LearnOnTheRoad."
    assert set(MESSAGES["de"]) == set(MESSAGES["en"])
