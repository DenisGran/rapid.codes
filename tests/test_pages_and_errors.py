"""The home page and the error responses (app/routers/pages.py, app/core/errors.py)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import shortener

HTML = {"Accept": "text/html"}  # what a browser sends when it opens a page


# --- Home page -----------------------------------------------------------------

@pytest.mark.parametrize("path", ["/", "/home"])
def test_home_page_shows_the_form(bare_client, path):
    # Also guards the route order: /home must not be caught by GET /{code} as a short code.
    res = bare_client.get(path)

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert 'id="shorten-form"' in res.text


# --- Unknown short code --------------------------------------------------------

def test_unknown_code_returns_404(bare_client):
    res = bare_client.get("/nope123", follow_redirects=False)

    assert res.status_code == 404
    assert res.json() == {"detail": "Short link not found."}


# --- Errors as HTML pages, for browsers ----------------------------------------

def assert_error_page(res, status_code, message):
    assert res.status_code == status_code
    assert res.headers["content-type"].startswith("text/html")
    assert f"<h1>{status_code}</h1>" in res.text
    assert message in res.text


def test_404_page_for_browsers(bare_client):
    res = bare_client.get("/nope123", headers=HTML)
    assert_error_page(res, 404, "Short link not found.")


def test_403_page_for_browsers(bare_client):
    res = bare_client.post("/shorten", json={"url": "https://example.com"}, headers=HTML)
    assert_error_page(res, 403, "Links can only be created on rapid.codes.")


def test_422_page_for_browsers(client):
    res = client.post("/shorten", json={"url": "http://localhost"}, headers=HTML)
    assert_error_page(res, 422, "Local or reserved addresses aren&#39;t allowed.")  # HTML-escaped


def test_429_page_for_browsers(client):
    for _ in range(10):
        client.post("/shorten", json={"url": "https://example.com"})

    res = client.post("/shorten", json={"url": "https://example.com"}, headers=HTML)
    assert_error_page(res, 429, "Too many links created. Please try again later.")


def test_json_is_the_default_without_accept_html(bare_client):
    res = bare_client.get("/nope123", headers={"Accept": "application/json"})
    assert res.json() == {"detail": "Short link not found."}


# --- Unexpected crashes --------------------------------------------------------

@pytest.fixture
def broken_shortener(monkeypatch):
    def crash(url):
        raise RuntimeError("database exploded at /secret/path")

    monkeypatch.setattr(shortener, "create_short_link", crash)


@pytest.fixture
def crash_client():
    # By default TestClient re-raises server errors in the test. Here we want the 500 response.
    return TestClient(app, raise_server_exceptions=False, headers={"Sec-Fetch-Site": "same-origin"})


def test_crash_returns_generic_500(crash_client, broken_shortener):
    res = crash_client.post("/shorten", json={"url": "https://example.com"})

    assert res.status_code == 500
    assert res.json() == {"detail": "Something went wrong on our end."}
    assert "secret" not in res.text  # no exception details leak to the client


def test_crash_page_for_browsers(crash_client, broken_shortener):
    res = crash_client.post("/shorten", json={"url": "https://example.com"}, headers=HTML)

    assert_error_page(res, 500, "Something went wrong on our end.")
    assert "Traceback" not in res.text
