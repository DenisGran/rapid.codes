from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core import config


def async_database_url(url: str) -> str:
    """Point a PostgreSQL URL at the asyncpg driver.

    Heroku gives "postgres://...", which SQLAlchemy doesn't accept; plain "postgresql://..." would
    use the default (blocking) driver. Both become "postgresql+asyncpg://...".
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url.removeprefix(prefix)
    return url


ENGINE_URL = async_database_url(config.DATABASE_URL)

# Heroku Postgres only accepts encrypted connections. "require" encrypts without checking the
# certificate, which is what Heroku documents. A local database usually has no SSL set up.
CONNECT_ARGS = {"ssl": "require"} if config.PROD else {}

# One shared pool of connections for the web app. Heroku Essential-0 allows 20 connections in total,
# so stay well under it (5 kept open + up to 5 extra under load) and leave room for one-off jobs.
# pool_pre_ping replaces connections the server closed while they sat idle.
engine: AsyncEngine = create_async_engine(
    ENGINE_URL,
    connect_args=CONNECT_ARGS,
    pool_size=5,
    max_overflow=5,
    pool_pre_ping=True,
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


def create_unpooled_engine() -> AsyncEngine:
    """An engine that opens a fresh connection each time, for one-off jobs (migrations, cleanup)."""
    return create_async_engine(ENGINE_URL, connect_args=CONNECT_ARGS, poolclass=NullPool)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one database session per request, closed when the request ends."""
    async with SessionLocal() as session:
        yield session
