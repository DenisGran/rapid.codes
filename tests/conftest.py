import asyncio
import os
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# app.core.config reads its settings on import, so set them before importing the app.
# Always overwritten, so a PUBLIC_HOST in your shell or CI can't change test results:
# the self-link cases expect rapid.codes.
os.environ["PUBLIC_HOST"] = "rapid.codes"

# Tests use their own database, never the one in DATABASE_URL: every test empties the links table.
# Read from the environment first, then from .env.
_dotenv = dotenv_values(PROJECT_ROOT / ".env")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or _dotenv.get("TEST_DATABASE_URL") or ""
_DEV_DATABASE_URL = os.environ.get("DATABASE_URL") or _dotenv.get("DATABASE_URL") or ""

# The app won't import without DATABASE_URL. Without a test database, a placeholder still lets the
# tests that don't touch the database (URL validation, config) run; the others fail with a clear message.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL or "postgresql://test-database-not-configured/none"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, select, text  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

from app.core import config  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.db.models import Link  # noqa: E402
from app.db.session import create_unpooled_engine, get_session  # noqa: E402
from app.main import app  # noqa: E402

# What a browser sends when the page itself calls POST /shorten (see app/core/security.py).
SAME_ORIGIN = {"Sec-Fetch-Site": "same-origin"}

NO_TEST_DATABASE = """\
These tests need a PostgreSQL test database.
Create one (e.g. `createdb -U postgres rapid_codes_test`) and set TEST_DATABASE_URL in .env:
  TEST_DATABASE_URL=postgresql://postgres:<password>@localhost:5432/rapid_codes_test"""


def _same_database(a: str, b: str) -> bool:
    def normalize(url: str) -> str:
        return url.split("://", 1)[-1].rstrip("/").lower()

    return bool(a and b) and normalize(a) == normalize(b)


@pytest.fixture(scope="session")
def database():
    """Migrate the test database to the latest schema; return a session factory for it."""
    if not TEST_DATABASE_URL:
        pytest.fail(NO_TEST_DATABASE, pytrace=False)
    if _same_database(TEST_DATABASE_URL, _DEV_DATABASE_URL):
        pytest.fail("TEST_DATABASE_URL is the same as DATABASE_URL. The tests would wipe it.", pytrace=False)

    alembic_config = Config(str(PROJECT_ROOT / "alembic.ini"))
    try:
        # From scratch each run: also checks that every migration can be undone.
        command.downgrade(alembic_config, "base")
        command.upgrade(alembic_config, "head")
    except Exception as exc:  # noqa: BLE001 - any connection problem gets the same advice
        pytest.fail(f"Couldn't set up the test database: {exc!r}\n\n{NO_TEST_DATABASE}", pytrace=False)

    # A fresh connection per use: TestClient runs each request in its own event loop, and a pooled
    # asyncpg connection can't move between loops.
    engine = create_unpooled_engine()
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def test_session():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    yield sessions
    app.dependency_overrides.pop(get_session, None)
    asyncio.run(engine.dispose())


@pytest.fixture
def db(database):
    """Run async database code from a test: db(lambda session: ...) returns its result.

    The links table starts empty in every test that uses this.
    """

    def run(fn):
        async def main():
            async with database() as session:
                return await fn(session)

        return asyncio.run(main())

    async def empty_links_table(session):
        await session.execute(text("TRUNCATE links RESTART IDENTITY"))
        await session.commit()

    run(empty_links_table)
    return run


@pytest.fixture
def link_count(db):
    """How many links are stored right now."""
    return lambda: db(lambda session: session.scalar(select(func.count()).select_from(Link)))


@pytest.fixture
def client(db):
    """A client that looks like the site's own page."""
    return TestClient(app, headers=SAME_ORIGIN)


@pytest.fixture
def bare_client(db):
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
