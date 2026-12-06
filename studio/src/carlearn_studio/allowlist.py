"""SSRF guard: Studio only ever fetches course content from allow-listed HTTPS hosts."""

from urllib.parse import urlsplit

ALLOWED_HOSTS: frozenset[str] = frozenset({"learn.microsoft.com"})


def is_allowed_url(url: str) -> bool:
    """Return True if ``url`` is an https URL on an allow-listed host (default port, no credentials)."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https" or parts.username is not None or parts.password is not None:
        return False
    if port not in (None, 443):
        return False
    host = (parts.hostname or "").rstrip(".").lower()
    return host in ALLOWED_HOSTS
