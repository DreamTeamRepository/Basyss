from collections.abc import Awaitable, Callable
from pathlib import Path

import sentry_sdk
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.errors import DomainError
from app.services import previews

FRONTEND_DIR = Path(__file__).parent / "frontend"


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


if settings.SENTRY_DSN and settings.FASTAPI_ENV != "development":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_HOST],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(DomainError)
def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.middleware("http")
async def link_previews(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """A los bots de vista previa (WhatsApp y otros) les da la página con su Open Graph."""
    path = request.url.path
    if (
        request.method in ("GET", "HEAD")
        and previews.is_page(path)
        and previews.is_preview_bot(request.headers.get("user-agent", ""))
    ):
        html = previews.render(
            previews.read_index(FRONTEND_DIR),
            previews.preview_for(path, request.url.query),
        )
        return HTMLResponse(html)
    return await call_next(request)


app.include_router(api_router, prefix=settings.API_V1_STR)

# Fotos y escudos guardados en disco local (app/core/storage.py).
Path(settings.MEDIA_DIR).mkdir(parents=True, exist_ok=True)
app.mount(settings.MEDIA_URL, StaticFiles(directory=settings.MEDIA_DIR), name="media")

app.frontend("/", directory=FRONTEND_DIR)
