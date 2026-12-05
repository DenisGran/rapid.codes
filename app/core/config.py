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

# PostgreSQL connection string. Heroku Postgres sets it automatically (postgres://...).
# Locally: postgresql://user:password@localhost:5432/rapid_codes
DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError(
        "The DATABASE_URL environment variable is not set. Set it to your PostgreSQL database, "
        "e.g. DATABASE_URL=postgresql://postgres:password@localhost:5432/rapid_codes"
    )

# How long a short link works. Expired links return 404 and are deleted by the daily cleanup job.
LINK_TTL_DAYS: int = int(os.getenv("LINK_TTL_DAYS", "30"))

# Set to true when running behind a proxy that appends the client IP to X-Forwarded-For
# (e.g. Heroku's router). Rate limiting then uses that IP instead of the proxy's.
# Leave false otherwise: without a proxy, clients could fake the header to dodge limits.
TRUST_PROXY_HEADERS: bool = os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true"
