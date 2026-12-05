import ipaddress
import re

from pydantic import BaseModel, HttpUrl, field_validator
from pydantic_core import PydanticCustomError

from app.core import config

MAX_URL_LENGTH = 2048
ALLOWED_PORTS = {"http": 80, "https": 443}

# Top-level names that never reach a public website:
# - local networks: localhost, local, internal, lan, home
# - reserved for testing/docs (RFC 2606): test, example, invalid
# - special-use, outside normal DNS: onion (Tor, RFC 7686), alt (RFC 9476)
RESERVED_TLDS = {
    "localhost", "local", "internal", "lan", "home",
    "test", "example", "invalid",
    "onion", "alt",
}

# A TLD that looks real: 2-63 ASCII letters. Not checked against the official TLD list.
TLD_PATTERN = re.compile(r"^[a-z]{2,63}$")

# Text that starts with a URL scheme, e.g. "https:", "mailto:", "javascript:".
SCHEME_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")

# Scheme added when the user types just "google.com".
DEFAULT_SCHEME = "https"


def invalid(message: str) -> PydanticCustomError:
    # A custom error type lets the error handler show this exact message to the user.
    return PydanticCustomError("invalid_url", message)


def add_default_scheme(text: str) -> str:
    """Turn "google.com" into "https://google.com". Text that already has a scheme is left alone."""
    if text.startswith("//"):  # scheme-relative, e.g. "//google.com"
        return f"{DEFAULT_SCHEME}:{text}"

    match = SCHEME_PATTERN.match(text)
    # A real scheme has no dot. "google.com:443" also matches the pattern, but that's host:port.
    # Non-http schemes (mailto:, javascript:, ftp://) are kept, so HttpUrl still rejects them.
    if match and "." not in match.group():
        return text

    return f"{DEFAULT_SCHEME}://{text}"


def normalize_host(host: str) -> str:
    # Same rules for the request's host and the configured PUBLIC_HOST, so they compare equally:
    # "WWW.Rapid.Codes." and "rapid.codes" both become "rapid.codes".
    return host.strip().lower().rstrip(".").removeprefix("www.")


class ShortenRequest(BaseModel):
    url: HttpUrl

    @field_validator("url", mode="before")
    @classmethod
    def normalize_input(cls, input_url):
        # Runs before parsing, so HttpUrl sees a full URL even when the user typed "google.com".

        # input_url can be an int, None, str or anything else the client sends in the `url` field.
        # Only strings are touched; anything else goes to HttpUrl, which rejects it.
        if not isinstance(input_url, str):
            return input_url

        url = add_default_scheme(input_url.strip())

        # Checked on the final URL (including any added "https://"), so stored URLs stay within the
        # limit. Also checked before parsing: HttpUrl has its own, longer limit (2083) that would
        # otherwise fire first with a generic error.
        if len(url) > MAX_URL_LENGTH:
            raise invalid(f"That URL is too long (max {MAX_URL_LENGTH} characters).")
        return url

    @field_validator("url", mode="after")
    @classmethod
    def check_url(cls, url: HttpUrl) -> HttpUrl:
        # Pydantic has already lowercased the host, turned Unicode domains into punycode,
        # and normalized odd IPv4 forms (2130706433, 0x7f.0.0.1, 127.1) to dotted form.
        if url.username or url.password:
            raise invalid("URLs with a username or password aren't allowed.")

        # url.port is never empty: with no port in the URL, Pydantic fills in 80 (http) or 443 (https).
        # So any other number means the user typed a custom port. (Typing :80/:443 explicitly is fine.)
        if url.port != ALLOWED_PORTS[url.scheme]:
            raise invalid("URLs with a custom port aren't allowed.")

        # Only for these checks: the stored URL keeps its "www.".
        # Otherwise "www.example" would count as a domain with the TLD "example".
        host = normalize_host(url.host or "")

        try:
            ipaddress.ip_address(host.strip("[]"))  # IPv6 hosts come wrapped in brackets
        except ValueError:
            pass  # not an IP address
        else:
            raise invalid("IP addresses are not allowed.")

        labels = host.split(".")

        if any(label.startswith("xn--") for label in labels):
            raise invalid("Internationalized (punycode) domains aren't allowed.")

        if labels[-1] in RESERVED_TLDS:
            raise invalid("Local or reserved addresses aren't allowed.")

        if len(labels) < 2 or not TLD_PATTERN.match(labels[-1]):
            raise invalid("That URL needs a valid domain, like example.com.")

        # Normalized here (not in config) so a PUBLIC_HOST like "www.rapid.codes" still matches.
        public_host = normalize_host(config.PUBLIC_HOST)
        if host == public_host or host.endswith("." + public_host):
            raise invalid(f"That's already a {public_host} link.")

        return url


class ShortenResponse(BaseModel):
    code: str
    short_url: str
    original_url: str
