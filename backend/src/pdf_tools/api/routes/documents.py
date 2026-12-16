from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.datastructures import UploadFile
from starlette.responses import FileResponse, Response

from pdf_tools.api.auth import Auth
from pdf_tools.api.schemas.documents import MergeRequest, UploadResponse
from pdf_tools.use_cases.documents import Documents


async def downloads() -> AsyncIterator[AsyncExitStack]:
    # Request-scoped dependencies close after FileResponse finishes or disconnects.
    async with AsyncExitStack() as stack:
        yield stack


Download = Annotated[AsyncExitStack, Depends(downloads)]


def documents_router(auth: Auth, documents: Documents) -> APIRouter:
    router = APIRouter(prefix="/api", dependencies=[Depends(auth.require)])

    @router.post("/npages")
    async def upload(request: Request) -> UploadResponse:
        if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "multipart/form-data":
            raise HTTPException(400, "Expected multipart/form-data")
        async with request.form(max_files=1, max_fields=2) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise HTTPException(400, "Missing file")
            if (file.content_type or "").partition(";")[0].strip() not in ("", "application/pdf"):
                raise HTTPException(400, "Only PDF files are allowed")
            stored = await documents.store(file.file)
        return UploadResponse(upload_id=stored.upload_id, pages=stored.pages)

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
        if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
            raise HTTPException(415, "Expected Content-Type: application/json")
        body = await request.body()
        try:
            model = MergeRequest.model_validate_json(body)
        except ValueError as exc:
            raise HTTPException(400, "Invalid JSON request body") from exc
        path = await stack.enter_async_context(documents.merge(model.command()))
        return FileResponse(path, media_type="application/pdf", filename="merged.pdf")

    return router
