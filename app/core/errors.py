from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.templating import templates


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


async def http_error_handler(request: Request, exc: StarletteHTTPException):
    return render_error(request, exc.status_code, str(exc.detail))


async def server_error_handler(request: Request, exc: Exception):
    return render_error(request, 500, "Something went wrong on our end.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(Exception, server_error_handler)
