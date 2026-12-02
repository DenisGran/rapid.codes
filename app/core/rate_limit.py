from fastapi import Request
from slowapi import Limiter

from app.core import config

# Per client IP. Several limits are separated by ";".
SHORTEN_LIMIT = "10/minute;100/day"


def client_ip(request: Request) -> str:
    """The IP address rate limits are counted against."""
    if config.TRUST_PROXY_HEADERS:
        # Heroku's router (like most proxies) appends the real client IP to the END of
        # X-Forwarded-For. Earlier entries come from the client and can be faked, so only
        # the last one is trusted.
        forwarded = request.headers.get("x-forwarded-for", "")
        last = forwarded.split(",")[-1].strip()
        if last:
            return last
    # Without a proxy, X-Forwarded-For is entirely client-controlled, so it's ignored.
    return request.client.host if request.client else "unknown"


# Counters are kept in memory: fine for a single process, reset on restart.
# With more than one dyno/worker, pass storage_uri="redis://..." so they share counts.
limiter = Limiter(key_func=client_ip)
