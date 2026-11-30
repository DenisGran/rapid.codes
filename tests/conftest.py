import os

# app.core.config requires PUBLIC_HOST and reads it on import, so set it before importing the app.
# setdefault keeps a value you've set yourself; the tests' self-link cases expect rapid.codes.
os.environ.setdefault("PUBLIC_HOST", "rapid.codes")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
def client():
    return TestClient(app)
