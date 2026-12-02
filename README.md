# rapid.codes

A simple URL shortener built with FastAPI.

## Quickstart

```bash
git clone https://github.com/DenisGran/rapid.codes.git
cd rapid.codes

python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

pip install -r requirements-dev.txt
cp .env.example .env            # Windows (cmd): copy .env.example .env

uvicorn app.main:app --reload --env-file .env
```

Open http://127.0.0.1:8000, paste a long URL and click **Shorten**.

## Configuration

Settings are read from environment variables. For local runs, put them in `.env` (see [`.env.example`](.env.example)).

| Variable      | Required | Default | Description |
|---------------|----------|---------|-------------|
| `PUBLIC_HOST` | **Yes**  | –       | Domain the app is served on, e.g. `rapid.codes`. Links to it can't be shortened again. |
| `PROD`        | No       | `false` | Set to `true` in production to turn off `/docs`, `/redoc` and `/openapi.json`. |

> [!IMPORTANT]
> The app won't start without `PUBLIC_HOST`. It stops with an error that names the missing variable.

## Running tests

```bash
python -m pytest
```

The tests set `PUBLIC_HOST` themselves, so no `.env` is needed.

## API

| Method | Path       | Description |
|--------|------------|-------------|
| `POST` | `/shorten` | Body `{"url": "https://example.com/..."}`. Returns the short link (`201`) or an error message (`422`). |
| `GET`  | `/{code}`  | Redirects to the original URL, or `404` if the code doesn't exist. |

With `PROD=false`, interactive docs are at http://127.0.0.1:8000/docs.

### URL rules

A URL is rejected if it:

- isn't `http` or `https`
- is longer than 2048 characters
- contains a username or password (`user:pass@`)
- uses a custom port (anything other than 80 / 443)
- points to an IP address (`127.0.0.1`, `192.168.1.1`, `[::1]`, …)
- uses a punycode or Unicode domain (`xn--…`, `münchen.de`)
- has no real-looking TLD (`http://foo`, `example.c0m`) or a local one (`localhost`, `.local`, `.internal`, …)
- points to `PUBLIC_HOST` itself

## Deployment

The `Procfile` starts the app with `uvicorn`. Before deploying, set these environment variables in your hosting provider's settings:

```
PUBLIC_HOST=rapid.codes
PROD=true
```

## Project structure

```
app/
├── core/       # config, error handlers, templates setup
├── routers/    # pages (/) and links (/shorten, /{code})
├── schemas/    # request/response models and URL validation
├── services/   # short-code generation and storage (in memory)
└── templates/  # HTML pages
tests/          # pytest suite
```
