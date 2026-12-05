"""Per-IP rate limit on POST /shorten (app/core/rate_limit.py)."""

from types import SimpleNamespace

from limits.storage import memory

LIMIT_PER_MINUTE = 10
MESSAGE = "Too many links created. Please try again later."


def shorten(client, headers=None, url="https://example.com/page"):
    return client.post("/shorten", json={"url": url}, headers=headers or {})


def use_up_limit(client, headers=None):
    for _ in range(LIMIT_PER_MINUTE):
        assert shorten(client, headers).status_code == 201


def test_requests_over_the_limit_get_429(client):
    use_up_limit(client)

    res = shorten(client)

    assert res.status_code == 429
    assert res.json() == {"detail": MESSAGE}


def test_daily_limit_across_minute_windows(client, monkeypatch):
    timestamp = [3600.0]
    monkeypatch.setattr(memory, "time", SimpleNamespace(time=lambda: timestamp[0]))

    for _ in range(100):
        assert shorten(client).status_code == 201
        timestamp[0] += 61

    assert shorten(client).status_code == 429


def test_blocked_request_creates_nothing(client):
    from app.services import shortener

    use_up_limit(client)
    before = dict(shortener.urls)
    shorten(client)

    assert shortener.urls == before


def test_invalid_urls_do_not_count(client):
    for _ in range(LIMIT_PER_MINUTE + 5):
        assert shorten(client, url="http://localhost").status_code == 422

    assert shorten(client).status_code == 201


def test_cross_site_requests_do_not_count(client):
    for _ in range(LIMIT_PER_MINUTE + 5):
        assert shorten(client, {"Sec-Fetch-Site": "cross-site"}).status_code == 403

    assert shorten(client).status_code == 201


# --- Client IP behind a proxy --------------------------------------------------

def forwarded(*ips):
    return {"X-Forwarded-For": ", ".join(ips)}


def test_each_forwarded_ip_has_its_own_limit(client, behind_proxy):
    use_up_limit(client, forwarded("1.1.1.1"))

    assert shorten(client, forwarded("1.1.1.1")).status_code == 429
    assert shorten(client, forwarded("2.2.2.2")).status_code == 201


def test_faking_earlier_forwarded_entries_does_not_bypass_limit(client, behind_proxy):
    # The proxy appends the real IP last; a client can only prepend fake ones.
    use_up_limit(client, forwarded("9.9.9.9", "1.1.1.1"))

    assert shorten(client, forwarded("8.8.8.8", "1.1.1.1")).status_code == 429


def test_repeated_forwarded_headers_use_the_last_entry_overall(client, behind_proxy):
    # Client sends two X-Forwarded-For lines; the proxy's IP ends up last in the combined list.
    real = [("X-Forwarded-For", "9.9.9.9"), ("X-Forwarded-For", "1.1.1.1")]
    use_up_limit(client, real)

    # A different fake first line doesn't give a fresh limit.
    faked = [("X-Forwarded-For", "8.8.8.8"), ("X-Forwarded-For", "1.1.1.1")]
    assert shorten(client, faked).status_code == 429


def test_empty_forwarded_header_falls_back_to_connection_ip(client, behind_proxy):
    # A blank last entry isn't an IP: the connection's own address is counted instead,
    # so the same blank header can't be used to share (or dodge) a limit.
    use_up_limit(client, forwarded(""))

    assert shorten(client).status_code == 429  # same connection IP, no header


def test_redirects_are_not_rate_limited(client):
    code = shorten(client).json()["code"]

    for _ in range(LIMIT_PER_MINUTE * 3):
        assert client.get(f"/{code}", follow_redirects=False).status_code == 307


def test_forwarded_header_ignored_without_proxy(client):
    # TRUST_PROXY_HEADERS is off: changing X-Forwarded-For doesn't give a new limit.
    use_up_limit(client, forwarded("1.1.1.1"))

    assert shorten(client, forwarded("2.2.2.2")).status_code == 429
