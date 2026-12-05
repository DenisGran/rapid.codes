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


# --- Without a scheme: https:// is added -----------------------------------------

@pytest.mark.parametrize(
    "typed, stored",
    [
        ("google.com", "https://google.com/"),
        ("www.google.com", "https://www.google.com/"),
        ("google.com/a/b?q=1#frag", "https://google.com/a/b?q=1#frag"),
        ("  google.com  ", "https://google.com/"),  # stray whitespace
        ("//google.com", "https://google.com/"),  # scheme-relative
        ("google.com:443", "https://google.com/"),  # host:port, not a scheme called "google.com"
        ("sub.example.co.uk/path", "https://sub.example.co.uk/path"),
        ("GOOGLE.COM", "https://google.com/"),
    ],
)
def test_adds_https_when_scheme_is_missing(typed, stored):
    assert str(ShortenRequest(url=typed).url) == stored


@pytest.mark.parametrize(
    "typed, stored",
    [
        ("http://google.com", "http://google.com/"),  # an explicit http:// is kept
        ("HTTP://google.com", "http://google.com/"),
        ("https://google.com", "https://google.com/"),
    ],
)
def test_keeps_explicit_scheme(typed, stored):
    assert str(ShortenRequest(url=typed).url) == stored


@pytest.mark.parametrize(
    "url, message",
    [
        ("google.com:8080", PORT),
        ("google.com:80", PORT),  # https:// is assumed, and 80 isn't the https port
        ("user@example.com", CREDENTIALS),
        ("127.0.0.1", IP),
        ("127.0.0.1/admin", IP),
        ("localhost", RESERVED),
        ("foo.example", RESERVED),
        ("google", NO_TLD),
        ("münchen.de", PUNYCODE),
        ("rapid.codes/abc", SELF_LINK),
        ("www.rapid.codes", SELF_LINK),
    ],
)
def test_scheme_less_urls_get_the_same_checks(url, message):
    error = error_of(url)
    assert error["type"] == "invalid_url"
    assert error["msg"] == message


def test_length_limit_counts_the_added_scheme():
    # "https://" is 8 characters, so a scheme-less URL may be 8 characters shorter than the limit.
    fits = "example.com/" + "a" * (MAX_URL_LENGTH - len("https://example.com/"))
    assert len(str(ShortenRequest(url=fits).url)) == MAX_URL_LENGTH

    assert error_of(fits + "a")["msg"] == TOO_LONG


# --- Length is measured on the stored (parsed) URL --------------------------------

@pytest.mark.parametrize(
    "start",
    [
        "example.com?",  # no scheme: https:// is added, then "/" is inserted before "?"
        "https://example.com?",  # "/" is inserted before "?"
        "https://example.com#",  # ...and before "#"
    ],
)
def test_parser_added_slash_counts_toward_limit(start):
    # Typed so the result is exactly the limit before parsing; the inserted "/" pushes it 1 over.
    typed = start + "a" * (MAX_URL_LENGTH - len(start) - (0 if start.startswith("https") else 8))
    assert error_of(typed)["msg"] == TOO_LONG


def test_percent_encoding_counts_toward_limit():
    # Each space is stored as "%20" (3 characters), so this 2048-character URL is stored much longer.
    typed = "https://example.com/" + " " * (MAX_URL_LENGTH - len("https://example.com/") - 1) + "x"
    assert len(typed) == MAX_URL_LENGTH
    assert error_of(typed)["msg"] == TOO_LONG


def test_stored_url_at_exactly_the_limit_is_accepted():
    # The slash is already there, so nothing is added: the stored URL is exactly the limit.
    typed = "https://example.com/?" + "a" * (MAX_URL_LENGTH - len("https://example.com/?"))
    assert len(str(ShortenRequest(url=typed).url)) == MAX_URL_LENGTH


def test_over_pydantic_limit_is_rejected_with_generic_error():
    # HttpUrl's own limit (2083) fires while parsing, before our check: rejected, generic message.
    assert error_of(url_of_length(2084))["type"] != "invalid_url"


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
        ("http://nas.home", RESERVED),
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
        "   ",
        "ftp://example.com",
        # Non-http schemes are kept as typed (https:// isn't added in front), so they're still rejected.
        "javascript:alert(1)",
        "JavaScript:alert(1)",
        "file:///etc/passwd",
        "mailto:someone@example.com",
        "data:text/html,hi",
        # "user:" looks like a scheme too, so this isn't turned into https://user:pw@... It's still
        # rejected, just with the generic message instead of the credentials one.
        "user:pw@example.com",
        # Same for "localhost:": read as a scheme (no dot), so it's not the "reserved" message.
        "localhost:3000",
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
