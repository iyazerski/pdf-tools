import asyncio
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from itertools import groupby
from operator import attrgetter
from pathlib import Path
from subprocess import CalledProcessError

from pdf_tools.domain.documents import LOSSLESS, InvalidDocument, Merge, Preview

GS = ("gs", "-q", "-dSAFER", "-dNOPAUSE", "-dBATCH")


class Busy(Exception):
    """No PDF processing slot became available before the queue timeout."""


async def run(*args: str, stdin: bytes | None = None) -> bytes:
    """Run a PDF tool, returning stdout for qpdf and raising on a nonzero exit."""
    process = await asyncio.create_subprocess_exec(
        *args, stdin=PIPE if stdin else DEVNULL, stdout=PIPE if args[0] == "qpdf" else DEVNULL, stderr=DEVNULL
    )

    try:
        output, _ = await process.communicate(stdin)
    finally:
        # Stop the child if the job times out or the caller cancels it.
        if process.returncode is None:
            process.kill()
            await process.wait()

    if process.returncode:
        raise CalledProcessError(process.returncode, args)
    return output or b""


class Processor:
    """Bound concurrent PDF jobs and serialize qpdf assembly."""

    def __init__(self, jobs: int, timeout: int) -> None:
        self.slots = asyncio.Semaphore(jobs)
        self.assembly = asyncio.Lock()
        self.timeout = timeout

    @asynccontextmanager
    async def job(self) -> AsyncGenerator[None]:
        """Reserve a slot with separate time limits for queueing and execution."""
        try:
            await asyncio.wait_for(self.slots.acquire(), self.timeout)
        except TimeoutError as exc:
            raise Busy from exc

        try:
            async with asyncio.timeout(self.timeout):
                yield
        finally:
            self.slots.release()

    async def count(self, path: Path) -> int:
        """Return the page count or raise InvalidDocument for an unreadable or empty PDF."""
        async with self.job():
            try:
                pages = int(await run("qpdf", "--warning-exit-0", "--show-npages", str(path)))
            except CalledProcessError as exc:
                raise InvalidDocument("File could not be read as a PDF") from exc

            if not pages:
                raise InvalidDocument("PDF has no pages")
            return pages

    async def render(self, source: Path, batch: Preview, directory: Path) -> None:
        """Write one JPEG per page, numbered from 1 within the batch."""
        async with self.job():
            await run(
                *GS,
                "-sDEVICE=jpeg",
                "-dJPEGQ=85",
                "-dTextAlphaBits=4",
                "-dGraphicsAlphaBits=4",
                f"-r{batch.dpi}",
                f"-dFirstPage={batch.first}",
                f"-dLastPage={batch.last}",
                f"-sOutputFile={directory}/%d.jpg",
                str(source),
            )

    async def merge(self, work: Path, inputs: dict[str, Path], request: Merge, *, whole: bool) -> Path:
        """Assemble the requested layout in the work directory, skipping recompression at full quality."""
        async with self.job():
            # Ghostscript can concatenate whole inputs without an intermediate PDF.
            if whole and request.quality < LOSSLESS:
                sources = list(inputs.values())
            else:
                # Feed ranges on stdin: 5000 alternating uploads can exceed ARG_MAX.
                args = ["--empty", "--warning-exit-0", "--stream-data=preserve", "--pages"]
                for key, refs in groupby(request.layout, attrgetter("upload")):
                    args.extend((str(inputs[key]), ",".join(str(ref.page) for ref in refs)))

                assembled = work / "merged.pdf"
                args.extend(("--", str(assembled)))
                async with self.assembly:
                    await run("qpdf", "@-", stdin="\n".join(args).encode() + b"\n")
                sources = [assembled]

            if request.quality == LOSSLESS:
                return sources[0]

            output = work / "compressed.pdf"
            await compress(sources, output, request.quality)
            return output


async def compress(sources: list[Path], output: Path, quality: int) -> None:
    """Combine the sources into one PDF with image resolution and compression set by quality."""
    ratio = (quality - 10) / 90
    dpi = round(72 + 228 * ratio)

    # pdfwrite takes JPEG quality from Distiller dictionaries, not -dJPEGQ.
    jpeg = f"<< /QFactor {2.4 - 2.25 * ratio:.2f} /Blend 1 /HSamples [2 1 1 2] /VSamples [2 1 1 2] >>"
    await run(
        *GS,
        "-sDEVICE=pdfwrite",
        "-dDownsampleColorImages=true",
        "-dDownsampleGrayImages=true",
        "-dDownsampleMonoImages=true",
        "-dColorImageDownsampleType=/Bicubic",
        "-dGrayImageDownsampleType=/Bicubic",
        f"-dColorImageResolution={dpi}",
        f"-dGrayImageResolution={dpi}",
        "-dMonoImageResolution=600",
        "-dPassThroughJPEGImages=false",
        f"-sOutputFile={output}",
        "-c",
        f"<< /ColorACSImageDict {jpeg} /GrayACSImageDict {jpeg} >> setdistillerparams",
        "-f",
        *map(str, sources),
    )
