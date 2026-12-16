from dataclasses import dataclass

MAX_FILE_BYTES = 30 << 20
MAX_PDFS = 10
MAX_PAGES = 5000
LOSSLESS = 100
THUMB_BATCH = 20


class InvalidDocument(Exception):
    pass


class MissingUpload(Exception):
    def __init__(self, upload_id: str) -> None:
        super().__init__("Unknown or expired upload")
        self.upload_id = upload_id


@dataclass(frozen=True, slots=True)
class Page:
    upload: str
    page: int


@dataclass(frozen=True, slots=True)
class Merge:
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
        for ref in self.layout:
            pages = counts[ref.upload]
            if not 1 <= ref.page <= pages:
                raise InvalidDocument(f"Invalid page {ref.page} (max {pages})")

    def is_concatenation(self, counts: dict[str, int]) -> bool:
        if sum(counts.values()) != len(self.layout):
            return False

        layout = iter(self.layout)
        for key, count in counts.items():
            for number in range(1, count + 1):
                ref = next(layout)
                if ref.upload != key or ref.page != number:
                    return False
        return True


@dataclass(frozen=True, slots=True)
class Preview:
    first: int
    last: int
    dpi: int


def preview(page: int, pages: int, kind: str) -> Preview:
    if not 1 <= page <= pages:
        raise InvalidDocument(f"Invalid page (must be between 1 and {pages})")
    if kind == "full":
        return Preview(page, page, 144)
    if kind not in ("", "thumb"):
        raise InvalidDocument("Invalid kind (must be thumb or full)")
    first = (page - 1) // THUMB_BATCH * THUMB_BATCH + 1
    return Preview(first, min(first + THUMB_BATCH - 1, pages), 40)
