"""Plugin settings (``plugins.entries.carlearn.settings`` in Hermes' config.yaml)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .i18n import DEFAULT_UI_LANGUAGE, resolve_ui_language

DEFAULT_ALLOWED_HOSTS: tuple[str, ...] = ("learn.microsoft.com",)
VOICES: tuple[str, ...] = ("female", "male")
MODEL_BACKENDS: frozenset[str] = frozenset({"copilot-sdk", "hermes"})
COPILOT_PROVIDERS: frozenset[str] = frozenset({"copilot", "copilot-acp"})


@dataclass(frozen=True)
class Settings:
    allowed_hosts: tuple[str, ...] = DEFAULT_ALLOWED_HOSTS
    quota_mb: int = 2048
    max_package_mb: int = 500
    max_packages: int = 50
    max_concurrent_jobs: int = 1
    job_timeout_minutes: int = 90
    model_backend: str = "copilot-sdk"
    studio_python: str = ""
    working_directory: str = ""
    completion_card: bool = True
    ui_language: str = DEFAULT_UI_LANGUAGE
    voice: str = ""  # "" = default voice of the course language
    extra_env: tuple[str, ...] = field(default_factory=tuple)

    @property
    def quota_bytes(self) -> int:
        return self.quota_mb * 1024 * 1024

    @property
    def max_package_bytes(self) -> int:
        return self.max_package_mb * 1024 * 1024

    @classmethod
    def from_getter(cls, get: Callable[[str, Any], Any]) -> Settings:
        """Build settings from ``get(key, default)`` (``ctx.get_config`` or a dict lookup), clamping every value."""
        d = cls()
        hosts = get("allowed_hosts", list(d.allowed_hosts))
        if isinstance(hosts, str):
            hosts = [h for h in hosts.replace(",", " ").split() if h]
        allowed = tuple(str(h).strip().lower().rstrip(".") for h in (hosts or []) if str(h).strip())
        backend = str(get("model_backend", d.model_backend) or d.model_backend).strip().lower()
        if backend not in MODEL_BACKENDS:
            backend = d.model_backend
        extra = get("extra_env", [])
        voice = str(get("voice", d.voice) or "").strip().lower()
        return cls(
            allowed_hosts=allowed or d.allowed_hosts,
            quota_mb=_clamp(get("quota_mb", d.quota_mb), 100, 1_000_000, d.quota_mb),
            max_package_mb=_clamp(get("max_package_mb", d.max_package_mb), 10, 1024, d.max_package_mb),
            max_packages=_clamp(get("max_packages", d.max_packages), 1, 1000, d.max_packages),
            max_concurrent_jobs=_clamp(get("max_concurrent_jobs", d.max_concurrent_jobs), 1, 4, d.max_concurrent_jobs),
            job_timeout_minutes=_clamp(
                get("job_timeout_minutes", d.job_timeout_minutes), 5, 600, d.job_timeout_minutes
            ),
            model_backend=backend,
            studio_python=str(get("studio_python", "") or "").strip(),
            working_directory=str(get("working_directory", "") or "").strip(),
            completion_card=bool(get("completion_card", d.completion_card)),
            ui_language=resolve_ui_language(str(get("ui_language", d.ui_language) or "")),
            voice=voice if voice in VOICES else d.voice,
            extra_env=tuple(str(e) for e in extra if isinstance(e, str)) if isinstance(extra, list) else (),
        )

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any] | None) -> Settings:
        data = dict(values or {})
        return cls.from_getter(lambda key, default: data.get(key, default))


def _clamp(value: Any, low: int, high: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))
