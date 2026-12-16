import asyncio
import shutil
from collections.abc import AsyncGenerator
from contextlib import ExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from pdf_tools.domain.documents import LOSSLESS, MAX_FILE_BYTES, InvalidDocument, Merge, Preview, preview
from pdf_tools.integrations.pdf import Processor
from pdf_tools.integrations.uploads import Upload, Uploads


@dataclass(frozen=True, slots=True)
class UploadResponse:
    upload_id: str
    pages: int


def save(file: BinaryIO, path: Path) -> None:
    if file.read(5) != b"%PDF-":
        raise InvalidDocument("File does not look like a PDF")
    with path.open("wb") as target:
        target.write(b"%PDF-")
        shutil.copyfileobj(file, target)
        if target.tell() > MAX_FILE_BYTES:
            raise InvalidDocument("File is too large (max 30 MB)")


class Documents:
    def __init__(self, uploads: Uploads, pdf: Processor) -> None:
        self.uploads = uploads
        self.pdf = pdf

    async def store(self, file: BinaryIO) -> UploadResponse:
        with self.uploads.staging() as path:
            await asyncio.to_thread(save, file, path)
            pages = await self.pdf.count(path)
            return UploadResponse(self.uploads.put(path, pages), pages)

    def delete(self, key: str) -> None:
        self.uploads.remove(key)

    @asynccontextmanager
    async def image(self, key: str, page: int, kind: str) -> AsyncGenerator[Path]:
        with self.uploads.hold(key) as upload:
            batch = preview(page, upload.pages, kind)
            directory = await self._render(upload, batch)
            yield directory / f"{page - batch.first + 1}.jpg"

    async def _render(self, upload: Upload, batch: Preview) -> Path:
        directory = upload.path.parent / f"{batch.dpi}-{batch.first}"
        if directory.exists():
            return directory

        async with upload.renders.setdefault(batch, asyncio.Lock()):
            if not directory.exists():
                # Publish only a finished batch. A failed render can be retried.
                with TemporaryDirectory(dir=upload.path.parent) as temp:
                    staging = Path(temp)
                    await self.pdf.render(upload.path, batch, staging)
                    if not (staging / f"{batch.last - batch.first + 1}.jpg").is_file():
                        raise InvalidDocument("Could not render all pages")
                    await asyncio.to_thread(staging.rename, directory)
        return directory

    @asynccontextmanager
    async def merge(self, request: Merge) -> AsyncGenerator[Path]:
        with ExitStack() as stack:
            keys = dict.fromkeys(ref.upload for ref in request.layout)
            held = {key: stack.enter_context(self.uploads.hold(key)) for key in keys}
            counts = {key: upload.pages for key, upload in held.items()}
            request.validate_pages(counts)
            inputs = {key: upload.path for key, upload in held.items()}
            whole = request.is_concatenation(counts)
            if whole and len(inputs) == 1 and request.quality == LOSSLESS:
                yield next(iter(inputs.values()))
                return

            with TemporaryDirectory(dir=self.uploads.root, prefix="merge-") as work:
                yield await self.pdf.merge(Path(work), inputs, request, whole=whole)
