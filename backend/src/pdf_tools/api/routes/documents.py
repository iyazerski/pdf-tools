from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.datastructures import UploadFile
from starlette.responses import FileResponse, Response

from pdf_tools.api.auth import Auth
from pdf_tools.api.schemas.documents import MergeRequest
from pdf_tools.use_cases.documents import Documents, UploadResponse


def media_type(value: str | None) -> str:
    """Normalize a Content-Type header without its parameters, defaulting to an empty string."""
    return (value or "").partition(";")[0].strip().lower()


async def downloads() -> AsyncIterator[AsyncExitStack]:
    """Keep files available until the response finishes or the client disconnects."""
    async with AsyncExitStack() as stack:
        yield stack


Download = Annotated[AsyncExitStack, Depends(downloads)]


def documents_router(auth: Auth, documents: Documents) -> APIRouter:
    """Require a valid session for all document operations."""
    router = APIRouter(prefix="/api", dependencies=[Depends(auth.require)])

    @router.post("/npages")
    async def upload(request: Request) -> UploadResponse:
        """Accept a multipart PDF and return its upload ID and page count."""
        if media_type(request.headers.get("content-type")) != "multipart/form-data":
            raise HTTPException(400, "Expected multipart/form-data")

        async with request.form(max_files=1, max_fields=2) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise HTTPException(400, "Missing file")
            if media_type(file.content_type) not in ("", "application/pdf"):
                raise HTTPException(400, "Only PDF files are allowed")

            return await documents.store(file.file)

    @router.delete("/upload/{upload}")
    async def delete(upload: str) -> Response:
        documents.delete(upload)
        return Response(status_code=204)

    @router.get("/page/{upload}/{page}")
    async def image(upload: str, page: int, stack: Download, kind: str = "thumb") -> FileResponse:
        path = await stack.enter_async_context(documents.image(upload, page, kind))
        return FileResponse(
            path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400, immutable"}
        )

    @router.post("/merge")
    async def merge(request: Request, stack: Download) -> FileResponse:
        """Validate the JSON layout and stream the resulting PDF as a download."""
        if media_type(request.headers.get("content-type")) != "application/json":
            raise HTTPException(415, "Expected Content-Type: application/json")

        body = await request.body()
        try:
            model = MergeRequest.model_validate_json(body)
        except ValueError as exc:
            raise HTTPException(400, "Invalid JSON request body") from exc

        path = await stack.enter_async_context(documents.merge(model.command()))
        return FileResponse(path, media_type="application/pdf", filename="merged.pdf")

    return router
