# rapid.codes

A simple URL shortener built with FastAPI.

## Quickstart

Developed and tested on Python 3.13.

```shell
git clone https://github.com/DenisGran/rapid.codes.git
cd rapid.codes

python -m venv .venv
.venv\Scripts\activate                # Windows
# source .venv/bin/activate           # macOS / Linux

pip install -r requirements-dev.txt   # app + test tools

copy .env.example .env                # Windows
# cp .env.example .env                # macOS / Linux

uvicorn app.main:app --reload --env-file .env
```

Open http://127.0.0.1:8000, paste a long URL and click **Shorten**.

There are two requirements files:

- `requirements.txt`: what the app needs to run. This is what the server installs in production.
- `requirements-dev.txt`: everything in `requirements.txt`, plus the tools for running tests (`pytest`, `httpx`). Use it on your own machine.

`.env` holds your local settings and is git-ignored, so each clone creates its own from `.env.example` (the `copy` / `cp` step above).

## Configuration

Settings are read from environment variables. For local runs, put them in `.env` (see [`.env.example`](.env.example)).

| Variable      | Required | Default | Description |
|---------------|----------|---------|-------------|
| `PUBLIC_HOST` | **Yes**  | –       | Domain the app is served on, e.g. `rapid.codes`. Links to it can't be shortened again. |
| `PROD`        | No       | `false` | Set to `true` in production to turn off `/docs`, `/redoc` and `/openapi.json`. |
| `TRUST_PROXY_HEADERS` | No | `false` | Set to `true` behind a proxy that appends the client IP to `X-Forwarded-For` (e.g. Heroku), so rate limits count per real client. Also makes the same-origin check read the original scheme from `X-Forwarded-Proto`. |

> [!IMPORTANT]
> The app won't start without `PUBLIC_HOST`. It stops with an error that names the missing variable.

## Running tests

```bash
python -m pytest
```

The tests set `PUBLIC_HOST` themselves, so no `.env` is needed.

## API

These endpoints serve the site's own page. They aren't a public API: requests from scripts or other websites are rejected (see [Abuse protection](#abuse-protection)).

| Method | Path       | Description |
|--------|------------|-------------|
| `POST` | `/shorten` | Body `{"url": "https://example.com/..."}`. Returns the short link (`201`), or an error message: `422` invalid URL, `403` not from this site, `429` rate limit. |
| `GET`  | `/{code}`  | Redirects to the original URL, or `404` if the code doesn't exist. |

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

> [!WARNING]
> Short links are also stored in memory for now, so they're lost when the app restarts (on Heroku, at least once a day).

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

The app is set up for Heroku. The `Procfile` is Heroku's file that says how to start the app (`uvicorn` on the port Heroku assigns). Other hosts ignore it: there, run the same command from the `Procfile`.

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
├── routers/    # pages (/) and links (/shorten, /{code})
├── schemas/    # request/response models and URL validation
├── services/   # short-code generation and storage (in memory)
└── templates/  # HTML pages
tests/          # pytest suite
```
