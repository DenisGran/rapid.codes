"""Database setup: connection URL handling and migrations (app/db/, migrations/)."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient

from app.db.models import Base
from app.db.session import async_database_url, engine, get_session
from app.main import app


@pytest.mark.parametrize(
    "url, expected",
    [
        # Heroku's format.
        ("postgres://u:p@host:5432/db", "postgresql+asyncpg://u:p@host:5432/db"),
        # The usual local format.
        ("postgresql://u:p@localhost/db", "postgresql+asyncpg://u:p@localhost/db"),
        # Already pointing at asyncpg: unchanged.
        ("postgresql+asyncpg://u:p@localhost/db", "postgresql+asyncpg://u:p@localhost/db"),
    ],
)
def test_database_url_uses_asyncpg(url, expected):
    assert async_database_url(url) == expected


def test_migrations_match_the_models(db):
    # The migrated test database has exactly the tables, columns and indexes the models describe.
    # Fails if a model changes without a new migration (create one with: alembic revision --autogenerate).
    async def differences(session):
        connection = await session.connection()
        return await connection.run_sync(
            lambda sync_connection: compare_metadata(MigrationContext.configure(sync_connection), Base.metadata)
        )

    assert db(differences) == []


def test_app_works_with_its_own_connection_pool(db, monkeypatch):
    # Other tests swap get_session for one without a pool (see conftest.py). This one runs the real
    # setup: the app's pooled engine, in one event loop for the whole client, as in production.
    monkeypatch.delitem(app.dependency_overrides, get_session)

    with TestClient(app, headers={"Sec-Fetch-Site": "same-origin"}) as client:
        code = client.post("/shorten", json={"url": "https://example.com/pool"}).json()["code"]
        res = client.get(f"/{code}", follow_redirects=False)
        # Close the pooled connections in the loop that opened them.
        client.portal.call(engine.dispose)

    assert res.status_code == 307
    assert res.headers["location"] == "https://example.com/pool"
