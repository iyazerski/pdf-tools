from pydantic import BaseModel, ConfigDict, Field

from pdf_tools.domain.documents import Merge, Page


class PageRef(BaseModel):
    model_config = ConfigDict(strict=True)
    upload: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    page: int


class MergeRequest(BaseModel):
    model_config = ConfigDict(strict=True)
    layout: list[PageRef]
    quality: int = 80

    def command(self) -> Merge:
        """Build a merge command that preserves page order and duplicates."""
        return Merge(tuple(Page(ref.upload, ref.page) for ref in self.layout), self.quality)
