import os

# app.core.config requires PUBLIC_HOST and reads it on import, so set it before importing the app.
# Always overwritten, so a PUBLIC_HOST in your shell or CI can't change test results:
# the self-link cases expect rapid.codes.
os.environ["PUBLIC_HOST"] = "rapid.codes"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import config  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.main import app  # noqa: E402

# What a browser sends when the page itself calls POST /shorten (see app/core/security.py).
SAME_ORIGIN = {"Sec-Fetch-Site": "same-origin"}


@pytest.fixture
def client():
    """A client that looks like the site's own page."""
    return TestClient(app, headers=SAME_ORIGIN)


@pytest.fixture
def bare_client():
    """A client that sends no browser headers, like plain curl."""
    return TestClient(app)


@pytest.fixture
def behind_proxy(monkeypatch):
    """Act as if the app runs behind Heroku's router: X-Forwarded-For/-Proto are trusted."""
    monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", True)


@pytest.fixture(autouse=True)
def reset_rate_limits():
    # Every test starts with fresh counters, so earlier tests can't use up the limit.
    limiter.reset()
