import os

# Set to True when deploying. Disables /docs, /redoc and /openapi.json.
# Can also be overridden with an environment variable: PROD=true
PROD: bool = os.getenv("PROD", "false").lower() == "true"
