from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.core.rate_limit import SHORTEN_LIMIT, limiter
from app.core.security import require_same_origin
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
async def shorten(payload: ShortenRequest, request: Request):
    original_url = str(payload.url)
    code = shortener.create_short_link(original_url)
    return ShortenResponse(
        code=code,
        short_url=str(request.base_url) + code,
        original_url=original_url,
    )


# Catch-all: must be registered after every other GET route (see main.py).
@router.get("/{code}", include_in_schema=False)
async def follow(code: str):
    target = shortener.get_original_url(code)
    if target is None:
        raise HTTPException(status_code=404, detail="Short link not found.")
    return RedirectResponse(target, status_code=307)
