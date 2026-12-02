import os

# Set to True when deploying. Disables /docs, /redoc and /openapi.json.
# Can also be overridden with an environment variable: PROD=true
PROD: bool = os.getenv("PROD", "false").lower() == "true"

# The domain this shortener is served on. Links to it (or its subdomains) can't be shortened again.
# Override with an environment variable: PUBLIC_HOST=example.com
PUBLIC_HOST: str = os.getenv("PUBLIC_HOST", "").strip().lower()
if not PUBLIC_HOST:
    raise RuntimeError(
        "The PUBLIC_HOST environment variable is not set. "
        "Set it to the domain this app is served on, e.g. PUBLIC_HOST=rapid.codes"
    )

# Set to true when running behind a proxy that appends the client IP to X-Forwarded-For
# (e.g. Heroku's router). Rate limiting then uses that IP instead of the proxy's.
# Leave false otherwise: without a proxy, clients could fake the header to dodge limits.
TRUST_PROXY_HEADERS: bool = os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true"
