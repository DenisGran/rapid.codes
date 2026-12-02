from urllib.parse import urlsplit

from fastapi import HTTPException, Request

CROSS_ORIGIN_MESSAGE = "Requests must come from the rapid.codes website."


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
    # Compared with the Host header, so it works on localhost and behind a proxy without config.
    origin = request.headers.get("origin")
    if origin is not None:
        host = request.headers.get("host", "")
        if origin != "null" and urlsplit(origin).netloc == host:
            return
        raise HTTPException(status_code=403, detail=CROSS_ORIGIN_MESSAGE)

    # Neither header: not a browser page (e.g. plain curl).
    raise HTTPException(status_code=403, detail=CROSS_ORIGIN_MESSAGE)
