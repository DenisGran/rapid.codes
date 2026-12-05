import secrets
import string
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import config
from app.db.models import Link

ALPHABET = string.ascii_letters + string.digits  # base62
CODE_LENGTH = 7

# 62^7 is about 3.5 trillion codes, so a repeat is very unlikely. If one happens, try a new code.
MAX_ATTEMPTS = 5


def now() -> datetime:
    return datetime.now(timezone.utc)


def generate_code() -> str:
    """A random CODE_LENGTH code. Uniqueness is enforced by the database, not here."""
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


async def create_short_link(session: AsyncSession, url: str) -> str:
    """Store the URL under a new unique code and return the code."""
    for _ in range(MAX_ATTEMPTS):
        created_at = now()
        link = Link(
            code=generate_code(),
            original_url=url,
            created_at=created_at,
            expires_at=created_at + timedelta(days=config.LINK_TTL_DAYS),
        )
        session.add(link)
        try:
            await session.commit()
            return link.code
        except IntegrityError:
            # The code is taken (the UNIQUE constraint on links.code). In PostgreSQL a failed
            # statement aborts the whole transaction, so roll back before trying again.
            await session.rollback()
    raise RuntimeError(f"Couldn't find a free short code in {MAX_ATTEMPTS} attempts.")


async def get_original_url(session: AsyncSession, code: str) -> str | None:
    """Return the original URL for a code, or None if it doesn't exist or has expired.

    Expired links stop working right away, even before the daily cleanup deletes them.
    """
    return await session.scalar(
        select(Link.original_url).where(Link.code == code, Link.expires_at > now())
    )


async def delete_expired(session: AsyncSession) -> int:
    """Delete every expired link and return how many were deleted."""
    result = await session.execute(delete(Link).where(Link.expires_at <= now()))
    await session.commit()
    return result.rowcount
