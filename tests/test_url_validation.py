"""Schema-level tests for the URL checks on ShortenRequest (app/schemas/url.py)."""

import pytest
from pydantic import ValidationError

from app.core import config
from app.schemas import ShortenRequest
from app.schemas.url import MAX_URL_LENGTH

TOO_LONG = "That URL is too long (max 2048 characters)."
CREDENTIALS = "URLs with a username or password aren't allowed."
PORT = "URLs with a custom port aren't allowed."
IP = "IP addresses are not allowed."
PUNYCODE = "Internationalized (punycode) domains aren't allowed."
RESERVED = "Local or reserved addresses aren't allowed."
NO_TLD = "That URL needs a valid domain, like example.com."
SELF_LINK = "That's already a rapid.codes link."


def url_of_length(length: int) -> str:
    base = "https://example.com/"
    return base + "a" * (length - len(base))


def error_of(url: str) -> dict:
    with pytest.raises(ValidationError) as exc_info:
        ShortenRequest(url=url)
    return exc_info.value.errors()[0]


# --- Accepted -----------------------------------------------------------------

@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://example.com",
        "http://example.com/path?q=1#frag",
        "https://sub.example.co.uk",
        "https://a.b.c.example.org/deep/path",
        "https://my-site.io",
        "https://example.com:443/x",  # explicit default port
        "http://example.com:80",  # explicit default port
        "http://example.com.",  # trailing dot (fully qualified)
        "https://EXAMPLE.com",  # uppercase host
        "https://example.travel",  # long TLD
        "https://notrapid.codes",  # only looks like the public host
        url_of_length(MAX_URL_LENGTH),
    ],
)
def test_accepts_valid_urls(url):
    assert ShortenRequest(url=url).url is not None


def test_www_is_kept_in_stored_url():
    assert ShortenRequest(url="https://www.example.com/x").url.host == "www.example.com"


# --- Rejected by our own checks (specific message) -----------------------------

@pytest.mark.parametrize(
    "url, message",
    [
        # Length
        (url_of_length(MAX_URL_LENGTH + 1), TOO_LONG),
        # Credentials
        ("https://user:pw@example.com", CREDENTIALS),
        ("https://user@example.com", CREDENTIALS),
        ("https://:pw@example.com", CREDENTIALS),
        # Ports
        ("http://example.com:8080", PORT),
        ("https://example.com:22", PORT),
        ("http://example.com:443", PORT),  # https port on http
        ("https://example.com:80", PORT),  # http port on https
        # IP addresses: all rejected, local or public
        # Loopback / private / link-local / unspecified IPv4
        ("http://127.0.0.1", IP),
        ("http://127.255.255.254", IP),
        ("http://10.0.0.1", IP),
        ("http://10.255.255.255", IP),
        ("http://172.16.5.4", IP),
        ("http://172.31.255.255", IP),
        ("http://192.168.1.1", IP),
        ("http://169.254.169.254", IP),  # cloud metadata endpoint
        ("http://0.0.0.0", IP),
        ("http://100.64.0.1", IP),  # carrier-grade NAT
        # Obfuscated IPv4 (normalized by Pydantic to 127.0.0.1)
        ("http://2130706433", IP),
        ("http://0x7f.0.0.1", IP),
        ("http://0177.0.0.1", IP),
        ("http://127.1", IP),
        # IPv6
        ("http://[::1]", IP),
        ("http://[::]", IP),
        ("http://[fd00::1]", IP),
        ("http://[fe80::1]", IP),
        ("http://[::ffff:127.0.0.1]", IP),
        ("http://[::ffff:192.168.0.1]", IP),
        # Public IPs
        ("http://8.8.8.8", IP),
        ("http://172.32.0.1", IP),  # just outside 172.16.0.0/12
        ("http://[2001:4860:4860::8888]", IP),
        ("http://[::ffff:8.8.8.8]", IP),
        # Punycode / Unicode domains
        ("https://xn--mnchen-3ya.de", PUNYCODE),
        ("https://a.xn--p1ai", PUNYCODE),
        ("https://münchen.de", PUNYCODE),
        ("https://xn--80ak6aa92e.com", PUNYCODE),
        # Local / reserved names
        ("http://localhost", RESERVED),
        ("http://localhost:80", RESERVED),
        ("http://app.localhost", RESERVED),
        ("http://printer.local", RESERVED),
        ("http://service.internal", RESERVED),
        ("http://router.lan", RESERVED),
        ("http://site.test", RESERVED),
        ("http://foo.invalid", RESERVED),
        ("https://foo.example", RESERVED),  # documentation-only TLD
        ("https://www.foo.example/x", RESERVED),
        ("https://abc.onion", RESERVED),  # Tor only
        ("https://foo.alt", RESERVED),  # non-DNS names
        # Missing or bad TLD
        ("http://foo", NO_TLD),
        ("http://www.foo", NO_TLD),  # "www." is ignored, leaving no TLD
        ("http://www.example", RESERVED),  # same, and "example" is itself reserved
        ("http://www.localhost", RESERVED),
        ("https://example.c0m", NO_TLD),
        ("https://example.c", NO_TLD),
        ("https://example.co-m", NO_TLD),
        # Self-links
        ("https://rapid.codes", SELF_LINK),
        ("https://rapid.codes/abc1234", SELF_LINK),
        ("https://www.rapid.codes", SELF_LINK),
        ("https://RAPID.CODES/x", SELF_LINK),
        ("https://rapid.codes.", SELF_LINK),
    ],
)
def test_rejects_with_specific_message(url, message):
    error = error_of(url)
    assert error["type"] == "invalid_url"
    assert error["msg"] == message


# --- Rejected by Pydantic's own URL parsing ------------------------------------

@pytest.mark.parametrize(
    "url",
    [
        "",
        "example.com",  # no scheme
        "ftp://example.com",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "mailto:someone@example.com",
        "https://",
        "not a url",
        # Numeric TLDs: the URL standard parses these hosts as IPv4, which fails.
        "https://example.123",
        "https://a.b.c.123",
        "https://example.0x1f",
        "https://999.999.999.999",
    ],
)
def test_rejects_unparseable_urls(url):
    assert error_of(url)["type"] != "invalid_url"


# --- Configuration -------------------------------------------------------------

def test_self_link_follows_public_host(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_HOST", "short.example.org")

    error = error_of("https://short.example.org/abc")
    assert error["msg"] == "That's already a short.example.org link."

    # The default host is no longer blocked once PUBLIC_HOST changes.
    assert ShortenRequest(url="https://rapid.codes/abc").url is not None


@pytest.mark.parametrize(
    "public_host",
    [
        "www.short.example.org",  # configured with www.
        "Short.Example.Org.",  # uppercase and trailing dot
        "  short.example.org  ",  # stray whitespace
    ],
)
@pytest.mark.parametrize(
    "url",
    [
        "https://short.example.org/x",
        "https://www.short.example.org/x",
        "https://sub.short.example.org/x",
    ],
)
def test_public_host_is_normalized(monkeypatch, public_host, url):
    monkeypatch.setattr(config, "PUBLIC_HOST", public_host)

    assert error_of(url)["msg"] == "That's already a short.example.org link."
