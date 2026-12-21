"""Search response positions and opt-in R0 candidate trace."""

from typing import Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    field_validator,
    model_validator,
)


class StagePos(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rank: int | None = Field(ge=1)
    score: FiniteFloat | None

    @model_validator(mode="after")
    def paired(self) -> Self:
        if (self.rank is None) != (self.score is None):
            raise ValueError("rank and score must be paired")
        return self


class TraceCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str
    rank: int = Field(ge=1)
    score: FiniteFloat
    p_yes: FiniteFloat | None = None
    bm25: StagePos | None = None
    knn: StagePos | None = None


class QueryRewriteTrace(BaseModel):
    """AG-01 debug view: what the caller sent vs what BM25/kNN/Drex received."""

    model_config = ConfigDict(extra="forbid")
    original_query: str
    # Deterministic pass (spoken numbers, currency); always applied, no LLM.
    normalized_query: str
    # Final text when the LLM changed it (voice turn, follow-up or weak-result retry).
    rewritten_query: str | None = None
    llm_used: bool = False
    llm_reason: Literal["voice", "weak_result", "history"] | None = None
    elapsed_ms: FiniteFloat
    over_budget: bool = False


class AgentStepTrace(BaseModel):
    """AG-02 debug view: one search -> judge -> refine step."""

    model_config = ConfigDict(extra="forbid")
    step: int = Field(ge=1)
    query: str
    hits: int = Field(ge=0)
    # Drex Max `noul` P(yes) that the hits together suffice; None = judge unavailable.
    sufficiency: FiniteFloat | None = None
    sufficient: bool = False
    # Query proposed for the next step (None on the last step / when it stops).
    refined_query: str | None = None
    elapsed_ms: FiniteFloat


class SearchTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bm25: list[TraceCandidate]
    knn: list[TraceCandidate]
    rrf: list[TraceCandidate]
    drex: list[TraceCandidate] | None = None
    drex_skipped: bool | None = None
    gemini_decisions: list[TraceCandidate] | None = None
    gemini_decisions_skipped: bool | None = None
    rerank: list[TraceCandidate] | None = None
    rerank_skipped: bool = False
    query_rewrite: QueryRewriteTrace | None = None
    agent_loop: list[AgentStepTrace] | None = None
    agent_loop_chosen_step: int | None = None
    # Machine code why the decision stage was skipped (http_429, timeout, ...).
    decision_skip_reason: str | None = None


class SearchScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_ids: list[str] | None = Field(default=None, max_length=50)
    doc_ids: list[str] | None = Field(default=None, max_length=200)
    # RG-METADATA-FILTERS: {"product": "slug"}; zawęża wyniki, ACL pozostaje nadrzędny.
    metadata: dict[str, str] | None = Field(default=None, max_length=4)

    @field_validator("group_ids")
    @classmethod
    def nonblank_groups(cls, values: list[str] | None) -> list[str] | None:
        if values is not None and any(not v.strip() for v in values):
            raise ValueError("blank group")
        return values


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class AgentSettings(BaseModel):
    """Phase J opt-in agent steps; both off by default (no contract change).

    `search_loop` (AG-02): search -> judge sufficiency -> refine, max 3 steps.
    `verify_grounding` (AG-03): per-sentence grounding check of /v1/answer text.
    """

    model_config = ConfigDict(extra="forbid")
    search_loop: bool = False
    verify_grounding: bool = False


# Decisions API models only (catalog 2026-12-09, output_modalities=decisions).
# No chat/reasoning path — Thinking N/A for these models.
GEMINI_DECISION_MODEL_ALLOWLIST: frozenset[str] = frozenset(
    {
        "google/gemini-decision-1",
        "liquid/d1.2",
        "cloudflare/clef-flash",
    }
)
DEFAULT_GEMINI_DECISION_MODEL = "google/gemini-decision-1"


class PipelineStages(BaseModel):
    """Per-query stage toggles. `drex` enables the decision-filter stage."""

    model_config = ConfigDict(extra="forbid")
    bm25: bool = True
    knn: bool = True
    drex: bool = True
    rerank: bool = True


class SearchPipelineSettings(BaseModel):
    """Optional funnel overrides for /v1/search and /v1/answer (D-123)."""

    model_config = ConfigDict(extra="forbid")
    stages: PipelineStages = Field(default_factory=PipelineStages)
    decider: Literal["drex_max", "gemini_decisions", "none"] = "gemini_decisions"
    gemini_model: str | None = None
    # Phase J (D-126): agent steps, off by default.
    agent: AgentSettings = Field(default_factory=AgentSettings)

    @model_validator(mode="after")
    def validate_pipeline(self) -> Self:
        if not self.stages.bm25 and not self.stages.knn:
            raise ValueError("at least one of bm25 or knn must be enabled")
        model = self.gemini_model
        if self.decider != "gemini_decisions":
            if model is not None:
                raise ValueError(
                    "gemini_model only allowed when decider=gemini_decisions"
                )
            return self
        resolved = model or DEFAULT_GEMINI_DECISION_MODEL
        if resolved not in GEMINI_DECISION_MODEL_ALLOWLIST:
            raise ValueError("gemini_model not in allowlist")
        self.gemini_model = resolved
        return self


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=2000)
    scope: SearchScope | None = None
    top_k: int = Field(default=5, ge=1, le=30, strict=True)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=5)
    pipeline: SearchPipelineSettings | None = None

    @field_validator("query")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("blank query")
        return value


class DrexStage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    p_yes: FiniteFloat


class GeminiDecisionsStage(DrexStage):
    """RG-rename-drex-fields (1.4.0): stage-neutral name of `DrexStage`; same value."""


class Stages(BaseModel):
    bm25: StagePos
    knn: StagePos
    rrf: StagePos
    # `drex` is deprecated (removed next contract version): use `gemini_decisions`.
    drex: DrexStage | None = None
    gemini_decisions: GeminiDecisionsStage | None = None
    rerank: StagePos | None = None


class Source(BaseModel):
    # Display text only ("Title, s. 4"). Clients must not parse it: the citation data
    # are the structured Fragment fields (title, page, page_end, section, content_hash).
    label: str
    url: str | None = None


def source_for(title: str, page: int | None) -> Source:
    """The one place that formats the display label of a cited source."""
    return Source(label=title if page is None else f"{title}, s. {page}")


class Fragment(BaseModel):
    rank: int = Field(ge=1)
    chunk_id: str
    doc_id: str
    title: str
    page: int | None = Field(ge=1)
    page_end: int | None = None
    section: str | None = None
    # SHA-256 of `text`: the version of the cited passage; changes when the document
    # is re-ingested with different content (RG-CITATION-SCHEMA).
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    text: str
    score: FiniteFloat
    source: Source
    stages: Stages


class DrexRejectedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str
    source: Source
    page: int | None = Field(ge=1)
    p_yes: FiniteFloat


class GeminiDecisionsRejectedItem(DrexRejectedItem):
    """RG-rename-drex-fields (1.4.0): stage-neutral name of `DrexRejectedItem`."""


class SearchResponse(BaseModel):
    trace_id: str
    query_class: Literal["retrieve", "decompose", "clarify", "refuse"]
    rewritten_query: str | None = None
    message: str | None = None
    abstain: bool
    degraded: list[
        Literal[
            "embedding_unavailable",
            "drex_skipped",
            "gemini_decisions_skipped",
            "rerank_skipped",
        ]
    ]
    results: list[Fragment]
    timings_ms: dict[str, float]
    trace: SearchTrace | None = None
    # `drex_rejected` is deprecated (removed in the next contract version).
    drex_rejected: list[DrexRejectedItem] | None = None
    gemini_decisions_rejected: list[GeminiDecisionsRejectedItem] | None = None


class StageEvent(BaseModel):
    stage: Literal["bm25_knn", "rrf", "drex", "gemini_decisions", "rerank"]
    elapsed_ms: float = Field(ge=0)
    candidates: int = Field(ge=0)
    # Opcjonalne — głównie etap decyzji (lejek / diagnostyka).
    status: Literal["ok", "disabled", "skipped", "error", "timeout"] | None = None
    reason: str | None = None
    model: str | None = None
    # D-128: soft 5 s budget exceeded (result used) / seconds waited on a 429 retry.
    soft_budget_exceeded: bool | None = None
    retry_after_s: float | None = None
    # D-129: osobne liczby list przed fuzją (stage=bm25_knn); lejek UI.
    bm25_candidates: int | None = Field(default=None, ge=0)
    knn_candidates: int | None = Field(default=None, ge=0)


class Error(BaseModel):
    error: str
    trace_id: str
