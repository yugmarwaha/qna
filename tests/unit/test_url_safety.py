"""Unit tests for services/url_safety.py (design 4.6.3)."""

import pytest

from app.config import settings
from app.services import url_safety
from app.services.url_safety import (
    UnsafeUrlError,
    check_fetch_url,
    check_repo_url,
    is_http_url,
)

PUBLIC = "93.184.216.34"


@pytest.fixture
def resolves(monkeypatch):
    """Make `_resolve` return a fixed address list and record the hosts it is asked for."""
    calls: list[str] = []

    def install(*addresses: str):
        def fake(host: str) -> list[str]:
            calls.append(host)
            return list(addresses)

        monkeypatch.setattr(url_safety, "_resolve", fake)
        return calls

    return install


@pytest.fixture
def production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")


@pytest.fixture
def development(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")


# ---------------------------------------------------------------------------
# is_http_url
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url", ["http://a.edu", "https://a.edu/x", "HTTPS://A.EDU", "Http://a.edu"]
)
def test_is_http_url_accepts_http_and_https(url):
    assert is_http_url(url)


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", "ftp://a.edu", "file:///etc/passwd", "a.edu", ""]
)
def test_is_http_url_rejects_other_schemes(url):
    assert not is_http_url(url)


# ---------------------------------------------------------------------------
# check_fetch_url: scheme
# ---------------------------------------------------------------------------


def test_fetch_allows_https(resolves, production):
    resolves(PUBLIC)
    check_fetch_url("https://cs.example.edu/syllabus")


def test_fetch_rejects_http_in_production(resolves, production):
    resolves(PUBLIC)
    with pytest.raises(UnsafeUrlError, match="scheme"):
        check_fetch_url("http://cs.example.edu/syllabus")


def test_fetch_allows_http_in_development(resolves, development):
    resolves(PUBLIC)
    check_fetch_url("http://cs.example.edu/syllabus")


@pytest.mark.parametrize(
    "url", ["ftp://cs.example.edu/x", "file:///etc/passwd", "javascript:alert(1)"]
)
def test_fetch_rejects_other_schemes_in_development(resolves, development, url):
    resolves(PUBLIC)
    with pytest.raises(UnsafeUrlError):
        check_fetch_url(url)


def test_fetch_scheme_is_case_insensitive(resolves, production):
    resolves(PUBLIC)
    check_fetch_url("HTTPS://cs.example.edu/")


# ---------------------------------------------------------------------------
# check_fetch_url: shape of the URL
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://user:pass@cs.example.edu/",
        "https://user@cs.example.edu/",
        "https://:pass@cs.example.edu/",
        "https://cs.example.edu@evil.example.com/",
    ],
)
def test_fetch_rejects_user_information(resolves, development, url):
    resolves(PUBLIC)
    with pytest.raises(UnsafeUrlError, match="user information"):
        check_fetch_url(url)


@pytest.mark.parametrize("host", ["chromadb", "ollama", "mysql", "localhost"])
def test_fetch_rejects_host_without_a_dot(resolves, development, host):
    calls = resolves("10.0.0.5")
    with pytest.raises(UnsafeUrlError, match="dot"):
        check_fetch_url(f"https://{host}:8000/")
    assert calls == []  # rejected before any lookup


def test_fetch_rejects_bad_port(resolves, development):
    resolves(PUBLIC)
    with pytest.raises(UnsafeUrlError, match="not valid"):
        check_fetch_url("https://cs.example.edu:99999/")


def test_fetch_rejects_non_numeric_port(resolves, development):
    resolves(PUBLIC)
    with pytest.raises(UnsafeUrlError, match="not valid"):
        check_fetch_url("https://cs.example.edu:abc/")


@pytest.mark.parametrize("url", ["https://", "https:///path", "", "not a url"])
def test_fetch_rejects_missing_host(resolves, development, url):
    resolves(PUBLIC)
    with pytest.raises(UnsafeUrlError):
        check_fetch_url(url)


def test_fetch_trims_surrounding_spaces(resolves, production):
    resolves(PUBLIC)
    check_fetch_url("  https://cs.example.edu/  ")


def test_fetch_resolves_the_host_name_only(resolves, production):
    calls = resolves(PUBLIC)
    check_fetch_url("https://cs.example.edu:8443/a/b?x=1#frag")
    assert calls == ["cs.example.edu"]


# ---------------------------------------------------------------------------
# check_fetch_url: addresses
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",  # loopback
        "10.1.2.3",  # private
        "172.16.0.9",  # private
        "192.168.1.1",  # private
        "169.254.169.254",  # link-local, cloud metadata
        "100.64.0.1",  # carrier-grade NAT
        "0.0.0.0",  # unspecified
        "::1",  # IPv6 loopback
        "fe80::1",  # IPv6 link-local
        "fd00::1",  # IPv6 unique local
        "::ffff:127.0.0.1",  # IPv4-mapped loopback
        "::ffff:10.0.0.1",  # IPv4-mapped private
        "::ffff:169.254.169.254",  # IPv4-mapped metadata
    ],
)
def test_fetch_rejects_non_global_resolution(resolves, production, address):
    resolves(address)
    with pytest.raises(UnsafeUrlError, match="private or internal"):
        check_fetch_url("https://cs.example.edu/")


def test_fetch_rejects_mixed_public_and_private(resolves, production):
    resolves(PUBLIC, "10.0.0.5")
    with pytest.raises(UnsafeUrlError, match="private or internal"):
        check_fetch_url("https://cs.example.edu/")


def test_fetch_rejects_private_listed_first(resolves, production):
    resolves("192.168.0.1", PUBLIC)
    with pytest.raises(UnsafeUrlError):
        check_fetch_url("https://cs.example.edu/")


def test_fetch_allows_several_public_addresses(resolves, production):
    resolves(PUBLIC, "2606:2800:220:1:248:1893:25c8:1946")
    check_fetch_url("https://cs.example.edu/")


def test_fetch_allows_ipv4_mapped_public_address(resolves, production):
    resolves(f"::ffff:{PUBLIC}")
    check_fetch_url("https://cs.example.edu/")


def test_fetch_rejects_zone_id_on_loopback(resolves, production):
    resolves("fe80::1%eth0")
    with pytest.raises(UnsafeUrlError):
        check_fetch_url("https://cs.example.edu/")


def test_fetch_rejects_empty_resolution(resolves, production):
    resolves()
    with pytest.raises(UnsafeUrlError):
        check_fetch_url("https://cs.example.edu/")


def test_fetch_reports_unresolvable_host(monkeypatch, production):
    def fail(host):
        raise UnsafeUrlError(f"Cannot resolve host '{host}'")

    monkeypatch.setattr(url_safety, "_resolve", fail)
    with pytest.raises(UnsafeUrlError, match="Cannot resolve"):
        check_fetch_url("https://nope.example.edu/")


def test_resolve_wraps_lookup_errors(monkeypatch):
    import socket

    def fail(*args, **kwargs):
        raise socket.gaierror("no such host")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    with pytest.raises(UnsafeUrlError, match="Cannot resolve"):
        url_safety._resolve("nope.example.edu")


# ---------------------------------------------------------------------------
# check_fetch_url: IP literals
# ---------------------------------------------------------------------------


def test_fetch_allows_public_ip_literal_without_lookup(resolves, production):
    calls = resolves("10.0.0.1")  # would fail if it were used
    check_fetch_url(f"https://{PUBLIC}/")
    assert calls == []


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1",
        "10.0.0.1",
        "169.254.169.254",
        "[::1]",
        "[fe80::1]",
        "[::ffff:127.0.0.1]",
        "[::ffff:10.0.0.1]",
    ],
)
def test_fetch_rejects_non_global_ip_literal(resolves, production, host):
    resolves(PUBLIC)
    with pytest.raises(UnsafeUrlError, match="private or internal"):
        check_fetch_url(f"https://{host}/")


def test_fetch_allows_public_ipv6_literal(resolves, production):
    resolves("10.0.0.1")
    check_fetch_url("https://[2606:2800:220:1:248:1893:25c8:1946]/")


# ---------------------------------------------------------------------------
# check_repo_url
# ---------------------------------------------------------------------------

REPO = "https://gitlab.example.com/acme/qna"


@pytest.fixture(autouse=True)
def gitlab_host(monkeypatch):
    monkeypatch.setattr(settings, "GITLAB_HOST", "gitlab.example.com")


def test_repo_allows_gitlab_host():
    check_repo_url(REPO)
    check_repo_url(REPO + ".git")
    check_repo_url(REPO + "/")


def test_repo_host_match_is_case_insensitive():
    check_repo_url("https://GITLAB.EXAMPLE.COM/group/project")


def test_repo_rejects_other_host():
    with pytest.raises(UnsafeUrlError, match="gitlab.example.com"):
        check_repo_url("https://github.com/group/project")


@pytest.mark.parametrize(
    "url",
    [
        "https://gitlab.example.com.evil.com/group/project",
        "https://evil.gitlab.example.com/group/project",
        "https://evil.com/gitlab.example.com/project",
    ],
)
def test_repo_rejects_look_alike_hosts(url):
    with pytest.raises(UnsafeUrlError):
        check_repo_url(url)


def test_repo_rejects_http():
    with pytest.raises(UnsafeUrlError, match="https"):
        check_repo_url("http://gitlab.example.com/group/project")


@pytest.mark.parametrize("scheme", ["ssh", "git", "ftp", "file"])
def test_repo_rejects_other_schemes(scheme):
    with pytest.raises(UnsafeUrlError, match="https"):
        check_repo_url(f"{scheme}://gitlab.example.com/group/project")


def test_repo_rejects_http_even_in_development(development):
    with pytest.raises(UnsafeUrlError, match="https"):
        check_repo_url("http://gitlab.example.com/group/project")


@pytest.mark.parametrize(
    "url",
    [
        "https://gitlab.example.com",
        "https://gitlab.example.com/",
        "https://gitlab.example.com//",
    ],
)
def test_repo_rejects_empty_path(url):
    with pytest.raises(UnsafeUrlError, match="no path"):
        check_repo_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://oauth2:token@gitlab.example.com/group/project",
        "https://user@gitlab.example.com/group/project",
    ],
)
def test_repo_rejects_user_information(url):
    with pytest.raises(UnsafeUrlError, match="user information"):
        check_repo_url(url)


def test_repo_rejects_bad_port():
    with pytest.raises(UnsafeUrlError, match="not valid"):
        check_repo_url("https://gitlab.example.com:99999/group/project")


def test_repo_uses_the_configured_host(monkeypatch):
    monkeypatch.setattr(settings, "GITLAB_HOST", "gitlab.example.edu")
    check_repo_url("https://gitlab.example.edu/group/project")
    with pytest.raises(UnsafeUrlError):
        check_repo_url(REPO)


def test_fetch_rejects_nat64_address(resolves, production):
    resolves("64:ff9b::a9fe:a9fe")
    with pytest.raises(UnsafeUrlError):
        check_fetch_url("https://cs.example.edu/")


def test_repo_rejects_a_port(production):
    with pytest.raises(UnsafeUrlError, match="port"):
        check_repo_url(f"https://{settings.GITLAB_HOST}:8443/group/repo")
