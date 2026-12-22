"""Deterministic retrieval metrics per pipeline stage (QA-22, quality-vision §4)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .match import DocIdMap, MissReason, match_evidence
from .models import GoldenCase, ManifestEntry
from .search import (
    SearchFragment,
    SearchResponse,
    SearchResultFragment,
    StageName,
)

HIT_CUTOFFS = (1, 5, 10)
RECALL_CUTOFFS = (1, 5, 10, 30)
NDCG_CUTOFF = 10


def stages_active(response: SearchResponse) -> set[StageName]:
    """Etapy oceniane w tym przebiegu (filtr decyzji/Cohere tylko gdy pipeline je wykonał)."""
    active = {StageName.BM25, StageName.KNN, StageName.RRF}
    if (
        "gemini_decisions_skipped" not in response.degraded
        and "gemini_decisions" in response.timings_ms
    ):
        active.add(StageName.DECISION)
    if any(
        frag.stages is not None
        and frag.stages.rerank is not None
        and frag.stages.rerank.rank is not None
        for frag in response.results
    ):
        active.add(StageName.RERANK)
    return active


def fragments_for_stage(response: SearchResponse, stage: StageName) -> list[SearchResultFragment]:
    keyed: list[tuple[int, SearchResultFragment]] = []
    if stage is StageName.DECISION:
        for frag in response.results:
            stages = frag.stages
            if (
                stages is None
                or stages.gemini_decisions is None
                or stages.gemini_decisions.p_yes is None
            ):
                continue
            rrf_rank = stages.rrf.rank if stages.rrf and stages.rrf.rank is not None else frag.rank
            keyed.append((rrf_rank, frag))
        keyed.sort(key=lambda item: item[0])
        return [frag for _, frag in keyed]
    for frag in response.results:
        stages = frag.stages
        if stages is None:
            continue
        pos = getattr(stages, stage.value, None)
        if pos is None or pos.rank is None:
            continue
        keyed.append((pos.rank, frag))
    keyed.sort(key=lambda item: item[0])
    return [frag for _, frag in keyed]


def doc_id_map_from_dict(raw: dict[str, str]) -> DocIdMap:
    return lambda uuid: raw.get(uuid)


@dataclass(frozen=True, slots=True)
class EvidenceOutcome:
    evidence_index: int
    hit: bool
    miss_reason: MissReason | None = None
    best_rank: int | None = None


@dataclass(frozen=True, slots=True)
class CaseStageMetrics:
    case_id: str
    stage: StageName
    hit_at: dict[int, bool] = field(default_factory=dict)
    recall_at: dict[int, float] = field(default_factory=dict)
    evidence: list[EvidenceOutcome] = field(default_factory=list)
    mrr: float = 0.0
    ndcg_at_10: float = 0.0
    error: str | None = None


def evaluate_case_stage(
    case: GoldenCase,
    response: SearchResponse,
    stage: StageName,
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None,
) -> CaseStageMetrics:
    ordered = fragments_for_stage(response, stage)
    outcomes: list[EvidenceOutcome] = []
    for idx, evidence in enumerate(case.expected_evidence):
        hit_rank: int | None = None
        miss: MissReason | None = (
            MissReason.NO_FRAGMENTS if not ordered else MissReason.QUOTE_NOT_FOUND
        )
        for pos, frag in enumerate(ordered, start=1):
            result = match_evidence(
                evidence, SearchFragment.model_validate(frag), refs, doc_id_map=doc_id_map
            )
            if result.hit:
                hit_rank = pos
                miss = None
                break
            miss = result.miss_reason
        outcomes.append(EvidenceOutcome(idx, hit_rank is not None, miss, hit_rank))

    n_ev = max(len(case.expected_evidence), 1)
    hit_at = {
        k: any(o.best_rank is not None and o.best_rank <= k for o in outcomes) for k in HIT_CUTOFFS
    }
    recall_at = {
        k: sum(1 for o in outcomes if o.best_rank is not None and o.best_rank <= k) / n_ev
        for k in RECALL_CUTOFFS
    }
    mrr = case_mrr(outcomes)
    ndcg = case_ndcg(outcomes, n_ev, NDCG_CUTOFF)
    return CaseStageMetrics(case.id, stage, hit_at, recall_at, outcomes, mrr=mrr, ndcg_at_10=ndcg)


def case_mrr(outcomes: list[EvidenceOutcome]) -> float:
    if not outcomes:
        return 0.0
    return sum(1.0 / o.best_rank if o.best_rank is not None else 0.0 for o in outcomes) / len(
        outcomes
    )


def case_ndcg(outcomes: list[EvidenceOutcome], n_evidence: int, k: int) -> float:
    dcg = sum(
        1.0 / math.log2(o.best_rank + 1)
        for o in outcomes
        if o.best_rank is not None and o.best_rank <= k
    )
    ideal = min(n_evidence, k)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal + 1))
    return dcg / idcg if idcg > 0 else 0.0


def aggregate_hit_rates(rows: list[CaseStageMetrics], k: int) -> float:
    if not rows:
        return 0.0
    return sum(1 for r in rows if r.hit_at.get(k)) / len(rows)


def aggregate_recall(rows: list[CaseStageMetrics], k: int) -> float:
    if not rows:
        return 0.0
    return sum(r.recall_at.get(k, 0.0) for r in rows) / len(rows)


def aggregate_mean(rows: list[CaseStageMetrics], field: str) -> float:
    if not rows:
        return 0.0
    total = sum(float(getattr(r, field)) for r in rows)
    return total / len(rows)


def build_evidence_trail(
    case: GoldenCase,
    response: SearchResponse,
    stage: StageName,
    metrics: CaseStageMetrics,
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None,
) -> dict[str, object]:
    """Minimalny ślad QA-06: hit_1/5/10, rank, opcjonalnie p_decision."""
    ranks = [o.best_rank for o in metrics.evidence if o.best_rank is not None]
    trail: dict[str, object] = {f"hit_{k}": bool(metrics.hit_at.get(k)) for k in HIT_CUTOFFS}
    trail["rank"] = min(ranks) if ranks else None
    if stage is StageName.DECISION:
        ordered = fragments_for_stage(response, StageName.DECISION)
        for evidence in case.expected_evidence:
            for frag in ordered:
                result = match_evidence(
                    evidence, SearchFragment.model_validate(frag), refs, doc_id_map=doc_id_map
                )
                if result.hit and frag.stages and frag.stages.gemini_decisions:
                    trail["p_decision"] = frag.stages.gemini_decisions.p_yes
                    return trail
        trail["p_decision"] = None
    return trail


def failures_for_report(
    case: GoldenCase,
    metrics_by_stage: dict[StageName, CaseStageMetrics],
) -> list[dict[str, object]]:
    rrf = metrics_by_stage.get(StageName.RRF)
    if rrf is None or rrf.hit_at.get(10):
        return []
    reasons: list[str] = []
    for ev in rrf.evidence:
        if not ev.hit and ev.miss_reason:
            reasons.append(f"ev{ev.evidence_index}:{ev.miss_reason}")
    return [{"case_id": case.id, "query": case.query[:120], "reasons": reasons or ["miss@10"]}]
