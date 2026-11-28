from fastapi import FastAPI

from app.core.config import APP_VERSION, PROD
from app.core.errors import register_error_handlers
from app.routers import links, pages

app = FastAPI(
    title="rapid.codes",
    description="A simple URL shortener.",
    version=APP_VERSION,
    # In production, turn off the interactive docs and the schema they read from.
    docs_url=None if PROD else "/docs",
    redoc_url=None if PROD else "/redoc",
    openapi_url=None if PROD else "/openapi.json",
)

register_error_handlers(app)

# Order matters: links has the catch-all "/{code}" route, so it goes last.
# Otherwise "/home" would be treated as a short code.
app.include_router(pages.router)
app.include_router(links.router)
