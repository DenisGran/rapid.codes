"""End-to-end tests for POST /shorten and the redirect, through the FastAPI app."""

import pytest

from app.core import config

GENERIC = "That doesn't look like a valid URL."


def test_shortens_valid_url(client):
    res = client.post("/shorten", json={"url": "https://example.com/some/page"})

    assert res.status_code == 201
    data = res.json()
    assert data["original_url"] == "https://example.com/some/page"
    assert data["short_url"].endswith("/" + data["code"])


def test_short_url_uses_forwarded_https_behind_proxy(client, monkeypatch):
    # Heroku ends HTTPS at its router and forwards plain HTTP with X-Forwarded-Proto: https.
    monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", True)

    res = client.post(
        "/shorten",
        json={"url": "https://example.com/page"},
        headers={"X-Forwarded-Proto": "https"},
    )

    data = res.json()
    assert data["short_url"] == f"https://testserver/{data['code']}"


@pytest.mark.parametrize(
    "proto, scheme",
    [
        ("HTTPS", "https"),  # uppercase is normalized
        ("javascript", "http"),  # not http/https: falls back to the real scheme
        ("ftp", "http"),
        ("https://evil.com", "http"),
        ("", "http"),
    ],
)
def test_short_url_scheme_is_only_ever_http_or_https(client, monkeypatch, proto, scheme):
    monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", True)

    res = client.post(
        "/shorten",
        json={"url": "https://example.com/page"},
        headers={"X-Forwarded-Proto": proto},
    )

    data = res.json()
    assert data["short_url"] == f"{scheme}://testserver/{data['code']}"


def test_short_url_ignores_forwarded_proto_without_proxy(client):
    # TRUST_PROXY_HEADERS is off: a client can't change the scheme of its short link.
    res = client.post(
        "/shorten",
        json={"url": "https://example.com/page"},
        headers={"X-Forwarded-Proto": "https"},
    )

    data = res.json()
    assert data["short_url"] == f"http://testserver/{data['code']}"


def test_short_link_redirects_to_original(client):
    code = client.post("/shorten", json={"url": "https://example.com/target"}).json()["code"]

    res = client.get(f"/{code}", follow_redirects=False)

    assert res.status_code == 307
    assert res.headers["location"] == "https://example.com/target"


def test_url_without_scheme_is_shortened_as_https(client):
    res = client.post("/shorten", json={"url": "google.com"})

    assert res.status_code == 201
    data = res.json()
    assert data["original_url"] == "https://google.com/"

    redirect = client.get(f"/{data['code']}", follow_redirects=False)
    assert redirect.headers["location"] == "https://google.com/"


def test_url_without_scheme_gets_specific_error(client):
    res = client.post("/shorten", json={"url": "localhost"})

    assert res.status_code == 422
    assert res.json() == {"detail": "Local or reserved addresses aren't allowed."}


@pytest.mark.parametrize(
    "url, message",
    [
        ("http://foo", "That URL needs a valid domain, like example.com."),
        ("http://localhost", "Local or reserved addresses aren't allowed."),
        ("http://192.168.1.1", "IP addresses are not allowed."),
        ("http://10.0.0.1", "IP addresses are not allowed."),
        ("http://8.8.8.8", "IP addresses are not allowed."),
        ("http://[::1]", "IP addresses are not allowed."),
        ("https://münchen.de", "Internationalized (punycode) domains aren't allowed."),
        ("https://user:pw@example.com", "URLs with a username or password aren't allowed."),
        ("http://example.com:8080", "URLs with a custom port aren't allowed."),
        ("https://rapid.codes/abc", "That's already a rapid.codes link."),
        # 2049 characters: over our limit, under Pydantic's own (2083), so our message is shown.
        ("https://example.com/" + "a" * 2029, "That URL is too long (max 2048 characters)."),
    ],
)
def test_rejects_with_specific_message(client, url, message):
    res = client.post("/shorten", json={"url": url})

    assert res.status_code == 422
    assert res.json() == {"detail": message}


@pytest.mark.parametrize(
    "body",
    [
        {"url": "not a url"},
        {"url": "ftp://example.com"},
        {"url": "https://example.123"},  # numeric TLD
        # Over Pydantic's own limit (2083): it fails while parsing, before our "too long" check.
        {"url": "https://example.com/" + "a" * 2100},
        {"url": 123},
        {"url": None},
        {},
        {"link": "https://example.com"},
    ],
)
def test_malformed_body_gets_generic_message(client, body):
    res = client.post("/shorten", json=body)

    assert res.status_code == 422
    assert res.json() == {"detail": GENERIC}


def test_invalid_json_gets_generic_message(client):
    res = client.post("/shorten", content="{not json", headers={"Content-Type": "application/json"})

    assert res.status_code == 422
    assert res.json() == {"detail": GENERIC}


def test_rejected_url_is_not_stored(client):
    from app.services import shortener

    before = dict(shortener.urls)
    client.post("/shorten", json={"url": "http://127.0.0.1/admin"})

    assert shortener.urls == before
