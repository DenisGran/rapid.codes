"""POST /shorten only accepts requests from the site's own pages (app/core/security.py)."""

import pytest

from app.core.security import CROSS_ORIGIN_MESSAGE

VALID = {"url": "https://example.com/page"}

# TestClient sends requests to http://testserver, so that's "our" origin here.
OWN_ORIGIN = "http://testserver"


def post(client, headers=None, body=VALID):
    return client.post("/shorten", json=body, headers=headers or {})


def test_same_origin_is_allowed(bare_client):
    res = post(bare_client, {"Sec-Fetch-Site": "same-origin"})
    assert res.status_code == 201


@pytest.mark.parametrize("fetch_site", ["cross-site", "same-site", "none", "something-else"])
def test_other_sec_fetch_site_values_are_rejected(bare_client, fetch_site):
    res = post(bare_client, {"Sec-Fetch-Site": fetch_site})

    assert res.status_code == 403
    assert res.json() == {"detail": CROSS_ORIGIN_MESSAGE}


def test_sec_fetch_site_wins_over_origin(bare_client):
    # A matching Origin can't rescue a request the browser marked as cross-site.
    res = post(bare_client, {"Sec-Fetch-Site": "cross-site", "Origin": OWN_ORIGIN})
    assert res.status_code == 403


def test_matching_origin_is_allowed_without_sec_fetch_site(bare_client):
    # Older browsers: no Sec-Fetch-Site, but Origin matches our own host.
    res = post(bare_client, {"Origin": OWN_ORIGIN})
    assert res.status_code == 201


@pytest.mark.parametrize("origin", ["HTTP://TESTSERVER", "http://TestServer"])
def test_origin_comparison_ignores_case(bare_client, origin):
    # Scheme and host are case-insensitive in URLs.
    res = post(bare_client, {"Origin": origin})
    assert res.status_code == 201


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.com",
        "http://testserver.evil.com",
        "http://evil.com:80",
        "http://testserver:8080",  # same host, different port
        "https://testserver",  # same host, different scheme
        "null",  # sandboxed iframes, some privacy settings
        "",
    ],
)
def test_other_origins_are_rejected(bare_client, origin):
    res = post(bare_client, {"Origin": origin})

    assert res.status_code == 403
    assert res.json() == {"detail": CROSS_ORIGIN_MESSAGE}


def test_behind_proxy_https_origin_matches_forwarded_proto(bare_client, behind_proxy):
    # The proxy ends HTTPS and forwards plain HTTP, saying so in X-Forwarded-Proto.
    res = post(bare_client, {"Origin": "https://testserver", "X-Forwarded-Proto": "https"})
    assert res.status_code == 201


def test_behind_proxy_http_origin_rejected_on_https_site(bare_client, behind_proxy):
    res = post(bare_client, {"Origin": "http://testserver", "X-Forwarded-Proto": "https"})
    assert res.status_code == 403


@pytest.mark.parametrize("proto", ["javascript", "ftp", "data", "https://evil.com", "", " "])
def test_behind_proxy_unexpected_forwarded_proto_cannot_match_origin(bare_client, behind_proxy, proto):
    # Only http/https are trusted. A bad value can't make a matching "<value>://testserver" origin.
    res = post(bare_client, {"Origin": f"{proto}://testserver", "X-Forwarded-Proto": proto})
    assert res.status_code == 403


@pytest.mark.parametrize("proto", ["javascript", "ftp", "https://evil.com", ""])
def test_behind_proxy_unexpected_forwarded_proto_falls_back_to_real_scheme(bare_client, behind_proxy, proto):
    # The header is ignored, so the real connection's scheme (http for TestClient) is used.
    res = post(bare_client, {"Origin": "http://testserver", "X-Forwarded-Proto": proto})
    assert res.status_code == 201


def test_behind_proxy_forwarded_proto_is_case_insensitive(bare_client, behind_proxy):
    res = post(bare_client, {"Origin": "https://testserver", "X-Forwarded-Proto": "HTTPS"})
    assert res.status_code == 201


def test_behind_proxy_forwarded_proto_uses_last_entry(bare_client, behind_proxy):
    # Proxies that append put their own value last; earlier entries can come from the client.
    res = post(bare_client, {"Origin": "https://testserver", "X-Forwarded-Proto": "http, https"})
    assert res.status_code == 201


def test_forwarded_proto_ignored_without_proxy(bare_client):
    # TRUST_PROXY_HEADERS is off: a client can't claim HTTPS to match an https:// origin.
    res = post(bare_client, {"Origin": "https://testserver", "X-Forwarded-Proto": "https"})
    assert res.status_code == 403


def test_request_without_browser_headers_is_rejected(bare_client):
    # e.g. plain curl
    res = post(bare_client)

    assert res.status_code == 403
    assert res.json() == {"detail": CROSS_ORIGIN_MESSAGE}


def test_cross_site_is_rejected_before_body_validation(bare_client):
    # A bad body still gets 403, not 422: other sites learn nothing about our validation.
    res = post(bare_client, {"Sec-Fetch-Site": "cross-site"}, body={"url": "not a url"})
    assert res.status_code == 403


def test_rejected_request_creates_nothing(bare_client):
    from app.services import shortener

    before = dict(shortener.urls)
    post(bare_client, {"Sec-Fetch-Site": "cross-site"})

    assert shortener.urls == before


def test_short_links_work_for_everyone(client, bare_client):
    # Redirects aren't protected: other sites linking to short links is the point.
    code = post(client).json()["code"]

    res = bare_client.get(f"/{code}", headers={"Sec-Fetch-Site": "cross-site"}, follow_redirects=False)

    assert res.status_code == 307
    assert res.headers["location"] == "https://example.com/page"
