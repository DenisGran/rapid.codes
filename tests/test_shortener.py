"""Short codes and link storage (app/services/shortener.py), against the test database."""

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import config
from app.db.models import Link
from app.services import shortener
from app.services.shortener import ALPHABET, CODE_LENGTH


def test_code_has_the_right_length_and_characters():
    for _ in range(100):
        code = shortener.generate_code()
        assert len(code) == CODE_LENGTH
        assert set(code) <= set(ALPHABET)


def stored_link(db, code) -> Link:
    return db(lambda session: session.scalar(select(Link).where(Link.code == code)))


def add_link(db, code, url="https://example.com/existing", expires_in=timedelta(days=1)):
    """Insert a row directly, bypassing create_short_link."""

    async def insert(session):
        created_at = shortener.now()
        session.add(Link(code=code, original_url=url, created_at=created_at, expires_at=created_at + expires_in))
        await session.commit()

    db(insert)


# --- Creating links ----------------------------------------------------------------

def test_same_url_twice_gets_two_codes(db):
    first = db(lambda session: shortener.create_short_link(session, "https://example.com/same"))
    second = db(lambda session: shortener.create_short_link(session, "https://example.com/same"))

    assert first != second


def test_link_expires_after_the_configured_days(db, monkeypatch):
    monkeypatch.setattr(config, "LINK_TTL_DAYS", 7)

    code = db(lambda session: shortener.create_short_link(session, "https://example.com/a"))

    link = stored_link(db, code)
    assert link.expires_at - link.created_at == timedelta(days=7)
    assert link.created_at.utcoffset() == timedelta(0)  # stored and read back as UTC


def test_taken_code_is_retried(db, monkeypatch):
    # Force a collision: the first code is already in the database, the second is free.
    add_link(db, "aaaaaaa")
    codes = iter(["aaaaaaa", "bbbbbbb"])
    monkeypatch.setattr(shortener, "generate_code", lambda: next(codes))

    code = db(lambda session: shortener.create_short_link(session, "https://example.com/new"))

    assert code == "bbbbbbb"
    assert stored_link(db, "aaaaaaa").original_url == "https://example.com/existing"  # not overwritten
    assert stored_link(db, "bbbbbbb").original_url == "https://example.com/new"


def test_gives_up_after_max_attempts(db, monkeypatch):
    add_link(db, "aaaaaaa")
    monkeypatch.setattr(shortener, "generate_code", lambda: "aaaaaaa")

    with pytest.raises(RuntimeError):
        db(lambda session: shortener.create_short_link(session, "https://example.com/new"))


# --- Expiry ------------------------------------------------------------------------

def test_expired_link_is_not_found(db):
    add_link(db, "expired", expires_in=timedelta(seconds=-1))

    assert db(lambda session: shortener.get_original_url(session, "expired")) is None


def test_expired_link_returns_404(client, db):
    add_link(db, "expired", expires_in=timedelta(seconds=-1))

    res = client.get("/expired", follow_redirects=False)

    assert res.status_code == 404
    assert res.json() == {"detail": "Short link not found."}


def test_delete_expired_removes_only_expired_links(db, link_count):
    add_link(db, "old1", expires_in=timedelta(days=-3))
    add_link(db, "old2", expires_in=timedelta(seconds=-1))
    add_link(db, "fresh", expires_in=timedelta(days=1))

    deleted = db(shortener.delete_expired)

    assert deleted == 2
    assert link_count() == 1
    assert db(lambda session: shortener.get_original_url(session, "fresh")) == "https://example.com/existing"


def test_cleanup_job_reports_what_it_deleted(db, link_count):
    # The exact command Heroku Scheduler runs, in its own process, against the test database.
    add_link(db, "old", expires_in=timedelta(days=-1))
    add_link(db, "fresh")

    result = subprocess.run(
        [sys.executable, "-m", "app.cleanup"],
        cwd=Path(__file__).resolve().parent.parent,
        env=dict(os.environ),  # conftest.py pointed DATABASE_URL at the test database
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Deleted 1 expired link."
    assert link_count() == 1
