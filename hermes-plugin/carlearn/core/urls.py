"""SSRF guard: only https URLs on allow-listed hosts may be handed to the pipeline."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit, urlunsplit

MAX_URL_LENGTH = 2048


class UrlRejectedError(ValueError):
    """The URL is not an allowed learning-content source."""


def validate_source_url(url: str, allowed_hosts: tuple[str, ...]) -> str:
    """Return the normalised URL or raise :class:`UrlRejectedError`.

    Rules: https only, default port, no credentials, no IP literals, host must equal an
    allow-listed host (an entry starting with ``.`` also allows its subdomains). Fragments
    are dropped.
    """
    if not isinstance(url, str) or not url.strip():
        raise UrlRejectedError("Es wurde keine URL angegeben.")
    raw = url.strip()
    if len(raw) > MAX_URL_LENGTH or any(ord(c) < 0x21 for c in raw):
        raise UrlRejectedError("Die URL ist ungültig.")
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError as exc:
        raise UrlRejectedError("Die URL ist ungültig.") from exc
    if parts.scheme.lower() != "https":
        raise UrlRejectedError("Nur https-URLs sind erlaubt.")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise UrlRejectedError("URLs mit Zugangsdaten sind nicht erlaubt.")
    if port not in (None, 443):
        raise UrlRejectedError("Nur der Standard-Port 443 ist erlaubt.")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UrlRejectedError("Die URL enthält keinen Host.")
    if _is_ip_literal(host):
        raise UrlRejectedError("IP-Adressen sind als Quelle nicht erlaubt.")
    if not is_host_allowed(host, allowed_hosts):
        allowed = ", ".join(allowed_hosts)
        raise UrlRejectedError(f"Quelle {host} ist nicht freigegeben. Erlaubt: {allowed}.")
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
