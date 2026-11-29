"""Types aligned with ``/v1/search`` Fragment (docs/api/search.openapi.yaml)."""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

DREX_PYES_THRESHOLD = 0.75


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
    CONTEXT = "context"


# Kolejność lejka (quality-vision §3); „cited” jest poza listami rankingowymi.
FUNNEL_STAGE_ORDER: tuple[StageName, ...] = (
    StageName.BM25,
    StageName.KNN,
    StageName.RRF,
    StageName.DREX,
    StageName.RERANK,
    StageName.CONTEXT,
)

STAGES_WITH_LIST_METRICS: tuple[StageName, ...] = FUNNEL_STAGE_ORDER

HIT_STAGES: tuple[StageName, ...] = (
    StageName.BM25,
    StageName.KNN,
    StageName.RRF,
    StageName.RERANK,
    StageName.CONTEXT,
)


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
    drex: DrexStage | None = None
    rerank: StagePos | None = None
    cited: bool | None = Field(
        default=None,
        description="Opcjonalne bench/R2: czy fragment trafił do cytatu w odpowiedzi",
    )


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
    costs_usd: dict[str, float] | None = Field(
        default=None,
        description="Opcjonalny koszt per etap (Langfuse/bench); poza szkicem OpenAPI",
    )
    rrf_pool: list[SearchResultFragment] | None = Field(
        default=None,
        description="Opcjonalna pełna lista po RRF (max 30) do precyzji filtra Drex w bench",
    )


def drex_skipped(response: SearchResponse) -> bool:
    return "drex_skipped" in response.degraded


def drex_passed(fragment: SearchResultFragment, response: SearchResponse) -> bool:
    if drex_skipped(response):
        return True
    stages = fragment.stages
    if stages is None or stages.drex is None:
        return True
    p_yes = stages.drex.p_yes
    if p_yes is None:
        return True
    return p_yes >= DREX_PYES_THRESHOLD
