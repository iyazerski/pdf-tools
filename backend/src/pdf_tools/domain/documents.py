from dataclasses import dataclass

MAX_FILE_BYTES = 30 << 20
MAX_PDFS = 10
MAX_PAGES = 5000
LOSSLESS = 100
THUMB_BATCH = 20


class InvalidDocument(Exception):
    """The PDF or requested operation violates a document constraint."""


class MissingUpload(Exception):
    """The requested upload is unknown or has expired."""

    def __init__(self, upload_id: str) -> None:
        super().__init__("Unknown or expired upload")
        self.upload_id = upload_id


@dataclass(frozen=True, slots=True)
class Page:
    """A one-based page reference within an upload."""

    upload: str
    page: int


@dataclass(frozen=True, slots=True)
class Merge:
    """An ordered selection that may repeat pages. Quality 100 skips recompression."""

    layout: tuple[Page, ...]
    quality: int

    def __post_init__(self) -> None:
        if not self.layout:
            raise InvalidDocument("Layout is empty")
        if len(self.layout) > MAX_PAGES:
            raise InvalidDocument(f"Too many pages (max {MAX_PAGES})")
        if not 10 <= self.quality <= LOSSLESS:
            raise InvalidDocument("Quality must be between 10 and 100")
        if len({ref.upload for ref in self.layout}) > MAX_PDFS:
            raise InvalidDocument(f"Too many PDFs (max {MAX_PDFS})")

    def validate_pages(self, counts: dict[str, int]) -> None:
        """Reject page numbers outside the bounds of their source PDFs."""
        for ref in self.layout:
            pages = counts[ref.upload]
            if not 1 <= ref.page <= pages:
                raise InvalidDocument(f"Invalid page {ref.page} (max {pages})")

    def is_concatenation(self, counts: dict[str, int]) -> bool:
        """Check whether the layout contains every page exactly once in the order given by counts."""
        if sum(counts.values()) != len(self.layout):
            return False

        # Compare in input order without building a second layout.
        layout = iter(self.layout)
        for key, count in counts.items():
            for number in range(1, count + 1):
                ref = next(layout)
                if ref.upload != key or ref.page != number:
                    return False

        return True


@dataclass(frozen=True, slots=True)
class Preview:
    """An inclusive, one-based page range rendered at a common resolution."""

    first: int
    last: int
    dpi: int


def preview(page: int, pages: int, kind: str) -> Preview:
    """Select a single full-size page or the thumbnail batch containing the requested page."""
    if not 1 <= page <= pages:
        raise InvalidDocument(f"Invalid page (must be between 1 and {pages})")

    if kind == "full":
        return Preview(page, page, 144)
    if kind not in ("", "thumb"):
        raise InvalidDocument("Invalid kind (must be thumb or full)")

    # Align batches so nearby thumbnail requests can share one render.
    first = (page - 1) // THUMB_BATCH * THUMB_BATCH + 1
    return Preview(first, min(first + THUMB_BATCH - 1, pages), 40)
