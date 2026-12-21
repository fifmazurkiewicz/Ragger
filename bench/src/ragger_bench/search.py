"""Types aligned with ``/v1/search`` Fragment (docs/api/search.openapi.yaml)."""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SearchFragment(BaseModel):
    """Pola fragmentu potrzebne do match; dodatkowe pola API są ignorowane (QA-05 / REV-01)."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    doc_id: str = Field(min_length=1)
    page: int = Field(gt=0)
    page_end: int | None = None
    text: str

    @model_validator(mode="after")
    def _page_range(self) -> Self:
        if self.page_end is not None and self.page_end < self.page:
            raise ValueError("page_end musi być >= page")
        return self


class StageName(StrEnum):
    BM25 = "bm25"
    KNN = "knn"
    RRF = "rrf"
    DREX = "drex"
    RERANK = "rerank"


class StagePos(BaseModel):
    model_config = ConfigDict(extra="ignore")

    rank: int | None = None
    score: float | None = None


class DrexStage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    p_yes: float | None = None


class FragmentStages(BaseModel):
    model_config = ConfigDict(extra="ignore")

    bm25: StagePos | None = None
    knn: StagePos | None = None
    rrf: StagePos | None = None
    gemini_decisions: DrexStage | None = None  # contract 2.0.0 (was `drex`)
    rerank: StagePos | None = None


class SearchResultFragment(SearchFragment):
    rank: int = Field(gt=0)
    chunk_id: str = ""
    title: str = ""
    score: float = 0.0
    stages: FragmentStages | None = None


class SearchResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    trace_id: str = ""
    query_class: str = "retrieve"
    abstain: bool = False
    degraded: list[str] = Field(default_factory=list)
    results: list[SearchResultFragment] = Field(default_factory=list)
    timings_ms: dict[str, float] = Field(default_factory=dict)
