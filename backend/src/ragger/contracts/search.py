"""Search response positions and opt-in R0 candidate trace."""

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat


class StagePos(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rank: int | None = Field(ge=1)
    score: FiniteFloat | None


class TraceCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str
    rank: int = Field(ge=1)
    score: FiniteFloat
    p_yes: FiniteFloat | None = None
    bm25: StagePos | None = None
    knn: StagePos | None = None


class SearchTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bm25: list[TraceCandidate]
    knn: list[TraceCandidate]
    rrf: list[TraceCandidate]
