from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Identity, MetaData, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Fixed names for constraints and indexes, so the migration files and the models agree on them.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Link(Base):
    __tablename__ = "links"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    original_url: Mapped[str] = mapped_column(Text)
    # Always timezone-aware UTC. Set by the app, not the database, so they're easy to test.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Indexed: every redirect and the daily cleanup filter on it.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
