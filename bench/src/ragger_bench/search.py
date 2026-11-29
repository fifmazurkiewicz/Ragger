"""Types aligned with ``/v1/search`` Fragment (docs/api/search.openapi.yaml)."""

from __future__ import annotations

from typing import Self

from pydantic import Field, model_validator

from .models import Strict


class SearchFragment(Strict):
    """Minimal fragment fields needed for evidence matching (QA-05)."""

    doc_id: str = Field(min_length=1)
    page: int = Field(gt=0)
    page_end: int | None = None
    text: str

    @model_validator(mode="after")
    def _page_range(self) -> Self:
        if self.page_end is not None and self.page_end < self.page:
            raise ValueError("page_end musi być >= page")
        return self
