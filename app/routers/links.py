from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import SHORTEN_LIMIT, limiter
from app.core.security import request_scheme, require_same_origin
from app.db.session import get_session
from app.schemas import ShortenRequest, ShortenResponse
from app.services import shortener

router = APIRouter()


# require_same_origin runs before the body is validated, so other sites get a 403 whatever they send.
# The rate limit only counts requests that passed that check and URL validation.
@router.post(
    "/shorten",
    response_model=ShortenResponse,
    status_code=201,
    dependencies=[Depends(require_same_origin)],
)
@limiter.limit(SHORTEN_LIMIT)
async def shorten(
    payload: ShortenRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    original_url = str(payload.url)
    code = await shortener.create_short_link(session, original_url)
    # Not request.base_url: behind Heroku's router the app receives plain HTTP, and Uvicorn
    # ignores X-Forwarded-Proto from the router's IP, so base_url would say "http://".
    # request_scheme() reads the browser's real scheme when TRUST_PROXY_HEADERS is on.
    return ShortenResponse(
        code=code,
        short_url=f"{request_scheme(request)}://{request.url.netloc}/{code}",
        original_url=original_url,
    )


# Catch-all: must be registered after every other GET route (see main.py).
@router.get("/{code}", include_in_schema=False)
async def follow(code: str, session: AsyncSession = Depends(get_session)):
    target = await shortener.get_original_url(session, code)
    if target is None:
        raise HTTPException(status_code=404, detail="Short link not found.")
    return RedirectResponse(target, status_code=307)
