"""Delete expired short links. Run once a day by Heroku Scheduler: python -m app.cleanup"""

import asyncio

from dotenv import load_dotenv

# Run on its own (not through uvicorn --env-file), so load .env for local runs.
# Variables already set in the environment (Heroku config vars, tests) take precedence.
load_dotenv()

from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

from app.db.session import create_unpooled_engine  # noqa: E402
from app.services import shortener  # noqa: E402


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
