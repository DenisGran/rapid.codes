"""Settings read from environment variables when the app starts (app/core/config.py).

Config is read once, on import. The test process has already imported it, so each test starts a
fresh Python process with its own environment variables.
"""

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Prints what the app serves, as "<path> <status>" lines, then whether the home page links to /docs.
PROBE = """
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
for path in ["/docs", "/redoc", "/openapi.json"]:
    print(path, client.get(path).status_code)
print("docs-link", 'href="/docs"' in client.get("/").text)
"""


def run_python(code: str, **env: str) -> subprocess.CompletedProcess:
    full_env = {k: v for k, v in os.environ.items() if k not in {"PUBLIC_HOST", "PROD"}}
    full_env.update(env)
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=PROJECT_ROOT,
        env=full_env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def probe(**env: str) -> dict[str, str]:
    result = run_python(PROBE, PUBLIC_HOST="rapid.codes", **env)
    assert result.returncode == 0, result.stderr
    return dict(line.split() for line in result.stdout.splitlines())


def test_docs_are_served_in_development():
    assert probe() == {"/docs": "200", "/redoc": "200", "/openapi.json": "200", "docs-link": "True"}


def test_prod_turns_off_docs():
    assert probe(PROD="true") == {"/docs": "404", "/redoc": "404", "/openapi.json": "404", "docs-link": "False"}


def test_prod_is_case_insensitive():
    assert probe(PROD="TRUE")["/docs"] == "404"


def test_missing_public_host_stops_the_app():
    result = run_python("import app.main")

    assert result.returncode != 0
    assert "RuntimeError" in result.stderr
    assert "PUBLIC_HOST" in result.stderr


def test_blank_public_host_stops_the_app():
    result = run_python("import app.main", PUBLIC_HOST="   ")

    assert result.returncode != 0
    assert "PUBLIC_HOST" in result.stderr


def test_public_host_is_stripped_and_lowercased():
    result = run_python("from app.core import config; print(config.PUBLIC_HOST)", PUBLIC_HOST="  Rapid.Codes  ")

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "rapid.codes"
