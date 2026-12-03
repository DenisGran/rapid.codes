from fastapi import FastAPI

from app.core.config import PROD
from app.core.errors import register_error_handlers
from app.core.rate_limit import limiter
from app.routers import links, pages

app = FastAPI(
    title="rapid.codes",
    description="A simple URL shortener.",
    # In production, turn off the interactive docs and the schema they read from.
    docs_url=None if PROD else "/docs",
    redoc_url=None if PROD else "/redoc",
    openapi_url=None if PROD else "/openapi.json",
)

register_error_handlers(app)

# slowapi looks the limiter up on app.state when a rate-limited route is called.
app.state.limiter = limiter

# Order matters: links has the catch-all "/{code}" route, so it goes last.
# Otherwise "/home" would be treated as a short code.
app.include_router(pages.router)
app.include_router(links.router)
