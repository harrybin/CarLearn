"""SSRF guard: only https URLs on allow-listed hosts may be handed to the pipeline."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit, urlunsplit

from .i18n import LocalizedError

MAX_URL_LENGTH = 2048


class UrlRejectedError(LocalizedError, ValueError):
    """The URL is not an allowed learning-content source."""


def validate_source_url(url: str, allowed_hosts: tuple[str, ...]) -> str:
    """Return the normalised URL or raise :class:`UrlRejectedError`.

    Rules: https only, default port, no credentials, no IP literals, host must equal an
    allow-listed host (an entry starting with ``.`` also allows its subdomains). Fragments
    are dropped.
    """
    if not isinstance(url, str) or not url.strip():
        raise UrlRejectedError.of("url.missing")
    raw = url.strip()
    if len(raw) > MAX_URL_LENGTH or any(ord(c) < 0x21 for c in raw):
        raise UrlRejectedError.of("url.invalid")
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError as exc:
        raise UrlRejectedError.of("url.invalid") from exc
    if parts.scheme.lower() != "https":
        raise UrlRejectedError.of("url.https_only")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise UrlRejectedError.of("url.credentials")
    if port not in (None, 443):
        raise UrlRejectedError.of("url.port")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UrlRejectedError.of("url.no_host")
    if _is_ip_literal(host):
        raise UrlRejectedError.of("url.ip_literal")
    if not is_host_allowed(host, allowed_hosts):
        allowed = ", ".join(allowed_hosts)
        raise UrlRejectedError.of("url.host_not_allowed", host=host, allowed=allowed)
    path = parts.path or "/"
    return urlunsplit(("https", host, path, parts.query, ""))


def is_host_allowed(host: str, allowed_hosts: tuple[str, ...]) -> bool:
    for entry in allowed_hosts:
        entry = entry.strip().lower().rstrip(".")
        if not entry:
            continue
        if entry.startswith("."):
            if host.endswith(entry) and len(host) > len(entry):
                return True
        elif host == entry:
            return True
    return False


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return host.replace(".", "").isdigit()
    return True
