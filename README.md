# rapid.codes

A simple URL shortener built with FastAPI.

## Quickstart

Developed and tested on Python 3.13, with PostgreSQL 17.

```shell
git clone https://github.com/DenisGran/rapid.codes.git
cd rapid.codes

python -m venv .venv
.venv\Scripts\activate                # Windows
# source .venv/bin/activate           # macOS / Linux

pip install -r requirements-dev.txt   # app + test tools

copy .env.example .env                # Windows
# cp .env.example .env                # macOS / Linux
# then set your PostgreSQL password in DATABASE_URL and TEST_DATABASE_URL

alembic upgrade head                  # create the tables (see Database below)
uvicorn app.main:app --reload --env-file .env
```

Open http://127.0.0.1:8000, paste a long URL and click **Shorten**.

There are two requirements files:

- `requirements.txt`: what the app needs to run, including the database libraries. This is what the server installs in production.
- `requirements-dev.txt`: everything in `requirements.txt`, plus the tools for running tests (`pytest`, `httpx`). Use it on your own machine.

`.env` holds your local settings and is git-ignored, so each clone creates its own from `.env.example` (the `copy` / `cp` step above).

## Configuration

Settings are read from environment variables. For local runs, put them in `.env` (see [`.env.example`](.env.example)).

| Variable      | Required | Default | Description |
|---------------|----------|---------|-------------|
| `PUBLIC_HOST` | **Yes**  | –       | Domain the app is served on, e.g. `rapid.codes`. Links to it can't be shortened again. |
| `DATABASE_URL` | **Yes** | –       | PostgreSQL connection string, e.g. `postgresql://postgres:<password>@localhost:5432/rapid_codes`. Heroku Postgres sets it automatically. |
| `LINK_TTL_DAYS` | No     | `30`    | How many days a short link works. Expired links return `404` and are deleted by the daily cleanup. |
| `TEST_DATABASE_URL` | Tests only | – | A separate database for the tests. They empty it on every run, so never point it at real data. |
| `PROD`        | No       | `false` | Set to `true` in production to turn off `/docs`, `/redoc` and `/openapi.json`. |
| `TRUST_PROXY_HEADERS` | No | `false` | Set to `true` behind a proxy that appends the client IP to `X-Forwarded-For` (e.g. Heroku), so rate limits count per real client. Also makes the same-origin check read the original scheme from `X-Forwarded-Proto`. |

> [!IMPORTANT]
> The app won't start without `PUBLIC_HOST` and `DATABASE_URL`. It stops with an error that names the missing variable.

## Database

Short links are stored in PostgreSQL, in one table (`links`). The code is in `app/db/`.

| Library | What it does |
|---------|--------------|
| [SQLAlchemy](https://www.sqlalchemy.org/) | Maps the `links` table to a Python class (`app/db/models.py`) and builds the SQL. |
| [asyncpg](https://github.com/MagicStack/asyncpg) | The driver that talks to PostgreSQL, without blocking the server while it waits. |
| [Alembic](https://alembic.sqlalchemy.org/) | Migrations: versioned scripts in `migrations/versions/` that create and change the tables. |

### Local setup

1. Install PostgreSQL 17 (Windows: `winget install PostgreSQL.PostgreSQL.17 --source winget`). The installer asks for a password for the `postgres` user.
2. Create two databases, one for the app and one for the tests:

   ```bash
   createdb -U postgres rapid_codes
   createdb -U postgres rapid_codes_test
   ```

   On Windows, `createdb` is in `C:\Program Files\PostgreSQLin`.
3. Put your password in `DATABASE_URL` and `TEST_DATABASE_URL` in `.env`.
4. Create the tables: `alembic upgrade head`.

### Changing the tables

Change the model in `app/db/models.py`, then generate and apply a migration:

```bash
alembic revision --autogenerate -m "add user_id to links"
alembic upgrade head
```

Read the generated file in `migrations/versions/` before committing it. A test fails if the models and migrations don't match.

### Expired links

Links expire `LINK_TTL_DAYS` (30) days after they're created. An expired link returns `404` right away. Once a day, `python -m app.cleanup` deletes expired rows (see [Deployment](#deployment)). After that, the code can in theory be handed out again, but with 62⁷ (about 3.5 trillion) possible codes, that's very unlikely.

## Running tests

```bash
python -m pytest
```

The tests need `TEST_DATABASE_URL` (in `.env` or the environment). They migrate that database from scratch and empty the `links` table before each test, so it must not be the database in `DATABASE_URL`; the tests refuse to run if it is. They set `PUBLIC_HOST` themselves.

## API

These endpoints serve the site's own page. They aren't a public API: requests from scripts or other websites are rejected (see [Abuse protection](#abuse-protection)).

| Method | Path       | Description |
|--------|------------|-------------|
| `POST` | `/shorten` | Body `{"url": "https://example.com/..."}`. Returns the short link (`201`), or an error message: `422` invalid URL, `403` not from this site, `429` rate limit. |
| `GET`  | `/{code}`  | Redirects to the original URL, or `404` if the code doesn't exist or has expired. |

With `PROD=false`, interactive docs are at http://127.0.0.1:8000/docs.

### URL rules

A URL is rejected if it:

- uses a scheme other than `http` or `https` (with no scheme, like `google.com`, `https://` is added)
- is longer than 2048 characters
- contains a username or password (`user:pass@`)
- uses a custom port (anything other than 80 / 443)
- points to an IP address (`127.0.0.1`, `192.168.1.1`, `[::1]`, …)
- uses a punycode or Unicode domain (`xn--…`, `münchen.de`)
- has no real-looking TLD (`http://foo`, `example.c0m`) or a local or reserved one (`localhost`, `.local`, `.internal`, `.test`, `.example`, `.onion`, …)
- points to `PUBLIC_HOST` itself

## Abuse protection

`POST /shorten` is meant to be used only by the site's own page:

- **Same-origin only.** Requests must carry the browser's `Sec-Fetch-Site: same-origin` header, or, in older browsers, an `Origin` matching the site. Other websites get `403`, and so does plain `curl`.
- **Rate limit.** 10 links per minute and 100 per day per IP. Over the limit returns `429`. Invalid URLs and rejected requests don't count.

Short links (`GET /{code}`) work for everyone.

To call the API from the command line while developing, send the header yourself:

```bash
curl -X POST http://127.0.0.1:8000/shorten \
  -H "Content-Type: application/json" \
  -H "Sec-Fetch-Site: same-origin" \
  -d '{"url": "https://example.com"}'
```

> [!NOTE]
> Rate-limit counters are kept in memory. They reset when the app restarts, and are only shared within one process. If you run more than one dyno or worker, move them to Redis (`storage_uri` in `app/core/rate_limit.py`).

## Deployment

The app is set up for Heroku. The `Procfile` is Heroku's file that says how to start the app:

- `release: alembic upgrade head` runs the database migrations on every deploy, before the new version starts.
- `web:` starts `uvicorn` on the port Heroku assigns.

Other hosts ignore the `Procfile`: there, run the same commands yourself.

### Heroku setup (once)

1. Add the database. This also sets `DATABASE_URL`:

   ```bash
   heroku addons:create heroku-postgresql:essential-0
   ```

2. Add Heroku Scheduler, then open its dashboard and add the job `python -m app.cleanup`, set to run **daily**:

   ```bash
   heroku addons:create scheduler:standard
   heroku addons:open scheduler
   ```

3. Set the config vars below. `LINK_TTL_DAYS` is optional.

In production (`PROD=true`) the database connection uses SSL, which Heroku Postgres requires.

Before deploying, set these environment variables in your hosting provider's settings:

```
PUBLIC_HOST=rapid.codes
PROD=true
TRUST_PROXY_HEADERS=true
```

`TRUST_PROXY_HEADERS=true` is right for Heroku, whose router appends the client IP to the end of `X-Forwarded-For`.

## Project structure

```
app/
├── core/       # config, error handlers, templates, same-origin check, rate limiting
├── db/         # database connection and table models
├── routers/    # pages (/) and links (/shorten, /{code})
├── schemas/    # request/response models and URL validation
├── services/   # short-code generation and link storage
├── templates/  # HTML pages
└── cleanup.py  # daily job: deletes expired links
migrations/     # Alembic database migrations
tests/          # pytest suite
```
