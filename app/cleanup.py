"""Delete expired short links. Run once a day by Heroku Scheduler: python -m app.cleanup"""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.session import create_unpooled_engine
from app.services import shortener


async def run() -> int:
    engine = create_unpooled_engine()
    try:
        async with async_sessionmaker(engine)() as session:
            return await shortener.delete_expired(session)
    finally:
        await engine.dispose()


def main() -> None:
    deleted = asyncio.run(run())
    print(f"Deleted {deleted} expired link{'' if deleted == 1 else 's'}.")


if __name__ == "__main__":
    main()
