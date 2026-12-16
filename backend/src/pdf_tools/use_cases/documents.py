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
    """Copy a PDF stream to disk, rejecting a missing PDF header or an oversized file."""
    if file.read(5) != b"%PDF-":
        raise InvalidDocument("File does not look like a PDF")

    with path.open("wb") as target:
        target.write(b"%PDF-")
        shutil.copyfileobj(file, target)
        if target.tell() > MAX_FILE_BYTES:
            raise InvalidDocument("File is too large (max 30 MB)")


class Documents:
    """Manage uploaded PDFs and keep source files available throughout each download."""

    def __init__(self, uploads: Uploads, pdf: Processor) -> None:
        self.uploads = uploads
        self.pdf = pdf

    async def store(self, file: BinaryIO) -> UploadResponse:
        """Cache the upload only after confirming a positive page count."""
        with self.uploads.staging() as path:
            await asyncio.to_thread(save, file, path)
            pages = await self.pdf.count(path)
            return UploadResponse(self.uploads.put(path, pages), pages)

    def delete(self, key: str) -> None:
        """Remove the upload if it is still cached."""
        self.uploads.remove(key)

    @asynccontextmanager
    async def image(self, key: str, page: int, kind: str) -> AsyncGenerator[Path]:
        """Keep the requested page's JPEG available for the duration of the download."""
        with self.uploads.hold(key) as upload:
            batch = preview(page, upload.pages, kind)
            directory = await self._render(upload, batch)

            # Ghostscript numbers output files from one within each batch.
            yield directory / f"{page - batch.first + 1}.jpg"

    async def _render(self, upload: Upload, batch: Preview) -> Path:
        """Reuse a cached batch or publish it once all its pages have rendered."""
        directory = upload.path.parent / f"{batch.dpi}-{batch.first}"
        if directory.exists():
            return directory

        # Another request may finish the same batch while we wait for the lock.
        async with upload.renders.setdefault(batch, asyncio.Lock()):
            if not directory.exists():
                with TemporaryDirectory(dir=upload.path.parent) as temp:
                    staging = Path(temp)
                    await self.pdf.render(upload.path, batch, staging)
                    if not (staging / f"{batch.last - batch.first + 1}.jpg").is_file():
                        raise InvalidDocument("Could not render all pages")

                    await asyncio.to_thread(staging.rename, directory)

        return directory

    @asynccontextmanager
    async def merge(self, request: Merge) -> AsyncGenerator[Path]:
        """Validate the layout and keep the result available until the caller finishes reading it."""
        with ExitStack() as stack:
            # Hold each source once, in order of first appearance in the layout.
            keys = dict.fromkeys(ref.upload for ref in request.layout)
            held = {key: stack.enter_context(self.uploads.hold(key)) for key in keys}

            counts = {key: upload.pages for key, upload in held.items()}
            request.validate_pages(counts)

            inputs = {key: upload.path for key, upload in held.items()}
            whole = request.is_concatenation(counts)

            # Serve an unchanged PDF directly to preserve its original bytes.
            if whole and len(inputs) == 1 and request.quality == LOSSLESS:
                yield next(iter(inputs.values()))
                return

            with TemporaryDirectory(dir=self.uploads.root, prefix="merge-") as work:
                yield await self.pdf.merge(Path(work), inputs, request, whole=whole)
