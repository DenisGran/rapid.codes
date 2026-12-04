from fastapi import HTTPException, Request

from app.core import config

CROSS_ORIGIN_MESSAGE = f"Links can only be created on {config.PUBLIC_HOST}."


def request_scheme(request: Request) -> str:
    """The scheme the browser used ("http" or "https")."""
    if config.TRUST_PROXY_HEADERS:
        # Heroku ends HTTPS at its router and forwards plain HTTP to the app,
        # passing the original scheme in X-Forwarded-Proto.
        # Only "http"/"https" are accepted; anything else falls back to the real connection's
        # scheme, so a bad header can't put e.g. "javascript://" into short links or origin checks.
        proto = request.headers.get("x-forwarded-proto", "").split(",")[-1].strip().lower()
        if proto in {"http", "https"}:
            return proto
    return request.url.scheme


def require_same_origin(request: Request) -> None:
    """Reject requests that weren't sent by a page on this site.

    Browsers add these headers themselves and page scripts can't change them,
    so another website's page can't pass this check. Non-browser tools (curl,
    scripts) can fake them, which is why rate limiting backs this up.
    """
    # Sent by every current browser: "same-origin", "same-site", "cross-site" or "none".
    fetch_site = request.headers.get("sec-fetch-site")
    if fetch_site is not None:
        if fetch_site == "same-origin":
            return
        raise HTTPException(status_code=403, detail=CROSS_ORIGIN_MESSAGE)

    # Older browsers: fall back to Origin, which they send on cross-site POSTs.
    # An origin is scheme + host + port, so all three must match: http://rapid.codes is a
    # different origin from https://rapid.codes.
    origin = request.headers.get("origin")
    if origin is not None:
        host = request.headers.get("host", "")
        if host and origin.lower() == f"{request_scheme(request)}://{host}".lower():
            return
        raise HTTPException(status_code=403, detail=CROSS_ORIGIN_MESSAGE)

    # Neither header: not a browser page (e.g. plain curl).
    raise HTTPException(status_code=403, detail=CROSS_ORIGIN_MESSAGE)
