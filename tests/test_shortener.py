"""Short-code generation and storage (app/services/shortener.py)."""

from app.services import shortener
from app.services.shortener import ALPHABET, CODE_LENGTH


def test_code_has_the_right_length_and_characters():
    for _ in range(100):
        code = shortener.generate_code()
        assert len(code) == CODE_LENGTH
        assert set(code) <= set(ALPHABET)


def test_stored_link_can_be_read_back():
    code = shortener.create_short_link("https://example.com/a")

    assert shortener.get_original_url(code) == "https://example.com/a"


def test_unknown_code_returns_none():
    assert shortener.get_original_url("doesNotExist") is None


def test_same_url_twice_gets_two_codes():
    first = shortener.create_short_link("https://example.com/same")
    second = shortener.create_short_link("https://example.com/same")

    assert first != second


def test_taken_code_is_never_reused(monkeypatch):
    # Force a collision: the first random code is already in use, the second is free.
    monkeypatch.setitem(shortener.urls, "aaaaaaa", "https://example.com/existing")
    choices = iter("a" * CODE_LENGTH + "b" * CODE_LENGTH)
    monkeypatch.setattr(shortener.secrets, "choice", lambda alphabet: next(choices))

    code = shortener.create_short_link("https://example.com/new")

    assert code == "bbbbbbb"
    assert shortener.urls["aaaaaaa"] == "https://example.com/existing"  # not overwritten
