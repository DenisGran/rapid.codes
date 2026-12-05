"""Database setup: connection URL handling and migrations (app/db/, migrations/)."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.db.models import Base
from app.db.session import async_database_url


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
