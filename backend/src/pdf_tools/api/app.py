import asyncio
import tempfile
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from pdf_tools.api.auth import Auth
from pdf_tools.api.routes.documents import documents_router
from pdf_tools.api.routes.site import site_router
from pdf_tools.config.settings import Settings
from pdf_tools.domain.documents import MAX_FILE_BYTES, InvalidDocument, MissingUpload
from pdf_tools.integrations.pdf import Busy, Processor
from pdf_tools.integrations.uploads import Uploads, workspace
from pdf_tools.use_cases.documents import Documents

BODY_LIMITS = {"/api/npages": MAX_FILE_BYTES + (1 << 20), "/api/merge": 1 << 20}


class BodyLimit:
    """Limit the total bytes and time available to read an HTTP request body."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Enforce the route's limits as the application reads each chunk."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Set both limits once so each chunk draws on the same budget.
        remaining = BODY_LIMITS.get(scope["path"], 4096)
        deadline = asyncio.get_running_loop().time() + 300

        async def limited() -> Message:
            """Read one chunk within the remaining time and byte limits."""
            nonlocal remaining

            try:
                async with asyncio.timeout_at(deadline):
                    message = await receive()
            except TimeoutError as exc:
                raise HTTPException(408, "Request timed out") from exc

            # Count actual bytes even when Content-Length is missing.
            remaining -= len(message.get("body", b""))
            if remaining < 0:
                raise HTTPException(413, "Request body is too large")
            return message

        await self.app(scope, limited, send)


def create_app(settings: Settings, root: Path | None = None) -> FastAPI:
    """Build the web app with its own upload cache and PDF job limits."""
    root = root or Path(tempfile.gettempdir()) / "pdf-tools"
    uploads = Uploads(root, settings.upload_cache_ttl_secs)
    documents = Documents(uploads, Processor(settings.max_pdf_jobs, settings.external_process_timeout_secs))
    auth = Auth(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        """Keep the workspace locked until the upload sweeper finishes cleanup."""
        with workspace(uploads.root):
            task = asyncio.create_task(uploads.sweep())
            try:
                yield
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(lifespan=lifespan, openapi_url=None)
    app.add_middleware(BodyLimit)
    app.include_router(site_router(auth))
    app.include_router(documents_router(auth, documents))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> PlainTextResponse:
        return PlainTextResponse(exc.detail, exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, exc: RequestValidationError) -> PlainTextResponse:
        return PlainTextResponse("Invalid request", 400)

    @app.exception_handler(InvalidDocument)
    async def invalid(_: Request, exc: InvalidDocument) -> PlainTextResponse:
        return PlainTextResponse(str(exc), 400)

    @app.exception_handler(MissingUpload)
    async def missing(request: Request, exc: MissingUpload) -> PlainTextResponse:
        # Tell the merge client which file to upload again.
        headers = {"Missing-Upload": exc.upload_id} if request.method == "POST" else {}
        return PlainTextResponse(str(exc), 404, headers=headers)

    @app.exception_handler(Busy)
    async def busy(_: Request, exc: Busy) -> PlainTextResponse:
        return PlainTextResponse("The server is busy, please try again shortly", 503, headers={"Retry-After": "30"})

    return app
