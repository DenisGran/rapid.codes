import os

# Set to True when deploying. Disables /docs, /redoc and /openapi.json.
# Can also be overridden with an environment variable: PROD=true
PROD: bool = os.getenv("PROD", "false").lower() == "true"

# Set automatically by the GitHub Actions deploy (e.g. "0.1.57").
# Falls back to a dev label when running locally.
APP_VERSION: str = os.getenv("APP_VERSION", "0.1.0-dev")
