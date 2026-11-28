import secrets
import string
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import PROD
from app.schemas import ShortenRequest, ShortenResponse

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")
templates.env.globals["show_docs"] = not PROD

app = FastAPI(
    title="rapid.codes",
    description="A simple URL shortener.",
    # In production, turn off the interactive docs and the schema they read from.
    docs_url=None if PROD else "/docs",
    redoc_url=None if PROD else "/redoc",
    openapi_url=None if PROD else "/openapi.json",
)

# In-memory store: short code -> original URL.
# Swap this for PostgreSQL (+ Redis cache) later.
urls: dict[str, str] = {}

ALPHABET = string.ascii_letters + string.digits  # base62
CODE_LENGTH = 7


def generate_code() -> str:
    while True:
        # Generating a CODE_LENGTH random code using secrets
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        if code not in urls:
            return code


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/home", response_class=HTMLResponse, include_in_schema=False)
async def home(request: Request):
    return templates.TemplateResponse(request, "home.html")


@app.post("/shorten", response_model=ShortenResponse, status_code=201)
async def shorten(payload: ShortenRequest, request: Request):
    code = generate_code()
    urls[code] = str(payload.url)
    return ShortenResponse(
        code=code,
        short_url=str(request.base_url) + code,
        original_url=urls[code],
    )


@app.get("/{code}", include_in_schema=False)
async def follow(code: str):
    target = urls.get(code)
    if target is None:
        raise HTTPException(status_code=404, detail="Short link not found.")
    return RedirectResponse(target, status_code=307)


# ---------- Error pages ----------

def wants_html(request: Request) -> bool:
    return "text/html" in request.headers.get("accept", "")


def render_error(request: Request, status_code: int, message: str):
    if wants_html(request):
        return templates.TemplateResponse(
            request,
            "error.html",
            {"status_code": status_code, "message": message},
            status_code=status_code,
        )
    return JSONResponse({"detail": message}, status_code=status_code)


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    return render_error(request, exc.status_code, str(exc.detail))


@app.exception_handler(Exception)
async def server_error_handler(request: Request, exc: Exception):
    return render_error(request, 500, "Something went wrong on our end.")
