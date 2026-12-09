"""URL checks for staff-entered resource URLs (design doc 4.6.3).

The backend can reach internal services (`chromadb`, `ollama`, `mysql`, ...), so a URL
that staff enter must not point at them. Both checks are blocking (they resolve the
host). Call them in the threadpool from async code.

The host is resolved once here and again when `httpx` connects, so a DNS rebinding attack
could still reach a private address. Only staff can register URLs, so we accept this
(design doc section 5).
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import SplitResult, urlsplit

from ..config import settings


_NAT64 = ipaddress.ip_network("64:ff9b::/96")


class UnsafeUrlError(ValueError):
    """The URL is not allowed. The message is safe to show to staff."""


def is_http_url(url: str) -> bool:
    """True if the URL starts with `http://` or `https://` (case-insensitive)."""
    return url.lower().startswith(("http://", "https://"))


def _resolve(host: str) -> list[str]:
    """All addresses of a host. Raises `UnsafeUrlError` if it does not resolve."""
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"Cannot resolve host '{host}'") from exc
    return [info[4][0] for info in infos]


def _is_global(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])  # drop an IPv6 zone id
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip in _NAT64:  # Python calls this range global, but it embeds an IPv4 address
        return False
    return ip.is_global


def _split(url: str) -> tuple[SplitResult, str]:
    """Parse a URL and apply the checks both functions share."""
    try:
        parts = urlsplit(url.strip())
        host = parts.hostname
        _ = parts.port  # raises ValueError for a bad port
    except ValueError as exc:
        raise UnsafeUrlError("The URL is not valid") from exc
    if not host:
        raise UnsafeUrlError("The URL has no host")
    if "@" in parts.netloc:
        raise UnsafeUrlError("The URL must not contain user information")
    return parts, host


def check_fetch_url(url: str) -> None:
    """Allow a URL for fetching a web page (syllabus, schedule).

    The scheme must be `https` (also `http` when `APP_ENV` is development). The URL has
    no user information. The host has a dot (a Compose service name has none). Every
    address the host resolves to is global.
    """
    parts, host = _split(url)
    allowed = ("https", "http") if settings.is_development else ("https",)
    if parts.scheme.lower() not in allowed:
        raise UnsafeUrlError(f"The URL scheme must be {' or '.join(allowed)}")

    try:
        ipaddress.ip_address(host)
        is_literal = True
    except ValueError:
        is_literal = False
    if not is_literal and "." not in host:
        raise UnsafeUrlError("The host name must contain a dot")

    addresses = [host] if is_literal else _resolve(host)
    if not addresses or not all(_is_global(a) for a in addresses):
        raise UnsafeUrlError("The URL points to a private or internal address")


def check_repo_url(url: str) -> None:
    """Allow a repository URL: `https` only, and the host must be `GITLAB_HOST`.

    The token and the `/-/blob/` link rules are GitLab-specific, so other hosts are
    rejected. No address check is needed: the host is fixed by the configuration.
    """
    parts, host = _split(url)
    if parts.scheme.lower() != "https":
        raise UnsafeUrlError("A repository URL must use https")
    if parts.port is not None:
        raise UnsafeUrlError("A repository URL must not contain a port")
    if host.lower() != settings.GITLAB_HOST.lower():
        raise UnsafeUrlError(f"Only repositories on {settings.GITLAB_HOST} are allowed")
    if not parts.path.strip("/"):
        raise UnsafeUrlError("The repository URL has no path")
