from collections.abc import Awaitable, Callable
from hashlib import sha256
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from starlette.responses import PlainTextResponse, RedirectResponse, Response

from pdf_tools.api.auth import Auth
from pdf_tools.config.settings import ROOT

DIST = ROOT / "frontend/dist"


def cached(data: bytes, media: str, cache: str) -> Callable[[Request], Awaitable[Response]]:
    """Build a response handler that honors If-None-Match for fixed content."""
    tag = f'"{sha256(data).hexdigest()[:16]}"'
    headers = {"Cache-Control": cache, "ETag": tag}

    async def serve(request: Request) -> Response:
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304, headers=headers)
        return Response(data, headers=headers, media_type=media)

    return serve


def site_router(auth: Auth) -> APIRouter:
    """Serve the prebuilt site, session routes, and health check."""
    router = APIRouter()

    # Hash the script and stylesheet once to version their URLs in the page.
    version = sha256()
    for path, media in {
        "static/app.js": "text/javascript",
        "static/styles.css": "text/css",
        "favicon.svg": "image/svg+xml",
        "og-image.svg": "image/svg+xml",
        "robots.txt": "text/plain",
        "sitemap.xml": "application/xml",
    }.items():
        data = (DIST / path).read_bytes()
        cache = "public, max-age=86400"
        if path.startswith("static/"):
            version.update(data)
            cache = "public, max-age=31536000, immutable"

        router.add_api_route("/" + path, cached(data, media, cache), methods=["GET", "HEAD"])

    templates = Path(__file__).resolve().parents[1] / "templates"
    template = Environment(loader=FileSystemLoader(templates), autoescape=True, undefined=StrictUndefined).get_template(
        "index.html"
    )

    # Pre-render each login state so requests only select a cached page.
    pages = {}
    for signed_in, error in ((True, False), (False, False), (False, True)):
        html = template.render(
            ASSET_VERSION=version.hexdigest()[:12], AUTH_DATA=int(signed_in), LOGIN_ERROR_DATA=int(error)
        )
        pages[signed_in, error] = cached(html.encode(), "text/html", "private, no-cache")

    @router.get("/healthz")
    async def health() -> PlainTextResponse:
        return PlainTextResponse("ok")

    @router.get("/favicon.ico")
    async def favicon() -> RedirectResponse:
        return RedirectResponse("/favicon.svg", 308)

    @router.get("/")
    async def index(request: Request) -> Response:
        signed_in = auth.signed_in(request)
        login_error = not signed_in and "login_error" in request.query_params
        return await pages[signed_in, login_error](request)

    @router.post("/login", dependencies=[Depends(auth.throttle)])
    async def login(
        request: Request, username: Annotated[str, Form()] = "", password: Annotated[str, Form()] = ""
    ) -> RedirectResponse:
        if not auth.sessions.matches(username, password):
            return RedirectResponse("/?login_error=1", 303)
        return auth.redirect(request, login=True)

    @router.post("/logout")
    async def logout(request: Request) -> RedirectResponse:
        return auth.redirect(request, login=False)

    return router
