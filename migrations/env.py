"""Runs Alembic migrations against DATABASE_URL, using the app's async engine settings."""

import asyncio
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy.engine import Connection

# `alembic upgrade head` doesn't go through uvicorn --env-file, so load .env here.
# Variables already set in the environment (Heroku config vars, tests) take precedence.
load_dotenv()

from app.db.models import Base  # noqa: E402
from app.db.session import create_unpooled_engine  # noqa: E402

alembic_config = context.config
if alembic_config.config_file_name is not None:
    fileConfig(alembic_config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_unpooled_engine()
    try:
        async with engine.connect() as connection:
            # Alembic itself isn't async: run it inside the async connection.
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    # `alembic upgrade head --sql`: print the SQL instead of running it.
    from app.db.session import ENGINE_URL

    context.configure(url=ENGINE_URL, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_async_migrations())
