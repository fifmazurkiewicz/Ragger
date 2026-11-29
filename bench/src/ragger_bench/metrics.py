"""Deterministic retrieval metrics per pipeline stage (QA-22, QA-06/07, quality-vision §4)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .match import DocIdMap, MissReason, match_evidence
from .models import GoldenCase, ManifestEntry
from .search import (
    HIT_STAGES,
    SearchFragment,
    SearchResponse,
    SearchResultFragment,
    StageName,
    drex_passed,
    drex_skipped,
)

HIT_CUTOFFS = (1, 5, 10)
RECALL_CUTOFFS = (1, 5, 10, 30)
NDCG_K = 10

STAGE_HIT_CUTOFFS: dict[StageName, tuple[int, ...]] = {
    StageName.BM25: HIT_CUTOFFS,
    StageName.KNN: HIT_CUTOFFS,
    StageName.RRF: HIT_CUTOFFS,
    StageName.DREX: (),
    StageName.RERANK: HIT_CUTOFFS,
    StageName.CONTEXT: (5,),
}


def _all_candidates(response: SearchResponse) -> list[SearchResultFragment]:
    if response.rrf_pool:
        return list(response.rrf_pool)
    return list(response.results)


def fragments_for_stage(response: SearchResponse, stage: StageName) -> list[SearchResultFragment]:
    keyed: list[tuple[int, SearchResultFragment]] = []
    for frag in _all_candidates(response):
        stages = frag.stages
        if stages is None:
            continue
        if stage == StageName.DREX:
            pos = stages.rrf
            if pos is None or pos.rank is None:
                continue
            if not drex_passed(frag, response):
                continue
            keyed.append((pos.rank, frag))
            continue
        if stage == StageName.RERANK:
            if "rerank_skipped" in response.degraded:
                keyed.append((frag.rank, frag))
                continue
            pos = stages.rerank
            if pos is None or pos.rank is None:
                continue
            keyed.append((pos.rank, frag))
            continue
        if stage == StageName.CONTEXT:
            keyed.append((frag.rank, frag))
            continue
        pos = getattr(stages, stage.value, None)
        if pos is None or pos.rank is None:
            continue
        keyed.append((pos.rank, frag))
    keyed.sort(key=lambda item: item[0])
    return [frag for _, frag in keyed]


def rank_for_evidence_at_stage(
    case: GoldenCase,
    response: SearchResponse,
    stage: StageName,
    evidence_index: int,
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None,
) -> tuple[int | None, float | None]:
    """Najlepszy rank dopasowanego dowodu na etapie; dla Drex — p_yes z trafionego fragmentu."""
    if evidence_index >= len(case.expected_evidence):
        return None, None
    evidence = case.expected_evidence[evidence_index]
    ordered = fragments_for_stage(response, stage)
    p_drex: float | None = None
    for pos, frag in enumerate(ordered, start=1):
        result = match_evidence(
            evidence, SearchFragment.model_validate(frag), refs, doc_id_map=doc_id_map
        )
        if result.hit:
            if stage == StageName.DREX and frag.stages and frag.stages.drex:
                p_drex = frag.stages.drex.p_yes
            return pos, p_drex
    if stage == StageName.DREX and ordered:
        for frag in ordered:
            result = match_evidence(
                evidence, SearchFragment.model_validate(frag), refs, doc_id_map=doc_id_map
            )
            if result.hit and frag.stages and frag.stages.drex:
                return None, frag.stages.drex.p_yes
    return None, p_drex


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
    mrr: float = 0.0
    ndcg_at_10: float = 0.0
    evidence: list[EvidenceOutcome] = field(default_factory=list)
    drex_filter_precision: float | None = None
    error: str | None = None


def _relevant_ranks(
    case: GoldenCase,
    ordered: list[SearchResultFragment],
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None,
) -> list[int]:
    ranks: list[int] = []
    for pos, frag in enumerate(ordered, start=1):
        for evidence in case.expected_evidence:
            if match_evidence(
                evidence, SearchFragment.model_validate(frag), refs, doc_id_map=doc_id_map
            ).hit:
                ranks.append(pos)
                break
    return ranks


def reciprocal_rank(relevant_ranks: list[int]) -> float:
    if not relevant_ranks:
        return 0.0
    return 1.0 / min(relevant_ranks)


def ndcg_at_k(relevant_ranks: list[int], k: int) -> float:
    if not relevant_ranks:
        return 0.0
    dcg = sum(1.0 / math.log2(r + 1) for r in relevant_ranks if r <= k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(relevant_ranks), k)))
    if idcg == 0:
        return 0.0
    return dcg / idcg


def drex_filter_precision_for_case(
    case: GoldenCase,
    response: SearchResponse,
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None,
) -> float | None:
    if drex_skipped(response):
        return None
    pool = response.rrf_pool or _all_candidates(response)
    rejected: list[SearchResultFragment] = []
    for frag in pool:
        stages = frag.stages
        if stages is None or stages.rrf is None or stages.rrf.rank is None:
            continue
        if stages.drex is None or stages.drex.p_yes is None:
            continue
        if drex_passed(frag, response):
            continue
        rejected.append(frag)
    if not rejected:
        return None
    bad = 0
    for frag in rejected:
        relevant = any(
            match_evidence(ev, SearchFragment.model_validate(frag), refs, doc_id_map=doc_id_map).hit
            for ev in case.expected_evidence
        )
        if not relevant:
            bad += 1
    return bad / len(rejected)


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
    cutoffs = STAGE_HIT_CUTOFFS.get(stage, HIT_CUTOFFS)
    hit_at = {
        k: any(o.best_rank is not None and o.best_rank <= k for o in outcomes) for k in cutoffs
    }
    recall_at = {
        k: sum(1 for o in outcomes if o.best_rank is not None and o.best_rank <= k) / n_ev
        for k in RECALL_CUTOFFS
    }
    rel = _relevant_ranks(case, ordered, refs, doc_id_map=doc_id_map)
    mrr = reciprocal_rank(rel)
    ndcg = ndcg_at_k(rel, NDCG_K) if stage in HIT_STAGES else 0.0
    drex_prec = drex_filter_precision_for_case(case, response, refs, doc_id_map=doc_id_map)
    if stage != StageName.DREX:
        drex_prec = None
    return CaseStageMetrics(
        case.id,
        stage,
        hit_at,
        recall_at,
        mrr,
        ndcg,
        outcomes,
        drex_prec,
    )


def aggregate_hit_rates(rows: list[CaseStageMetrics], k: int) -> float:
    if not rows:
        return 0.0
    return sum(1 for r in rows if r.hit_at.get(k)) / len(rows)


def aggregate_recall(rows: list[CaseStageMetrics], k: int) -> float:
    if not rows:
        return 0.0
    return sum(r.recall_at.get(k, 0.0) for r in rows) / len(rows)


def aggregate_mean(rows: list[CaseStageMetrics], attr: str) -> float:
    if not rows:
        return 0.0
    total = sum(float(getattr(r, attr)) for r in rows)
    return total / len(rows)


def aggregate_drex_precision(rows: list[CaseStageMetrics]) -> float | None:
    values = [r.drex_filter_precision for r in rows if r.drex_filter_precision is not None]
    if not values:
        return None
    return sum(values) / len(values)


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil(pct / 100.0 * len(ordered)) - 1))
    return ordered[idx]


@dataclass(frozen=True, slots=True)
class LatencySummary:
    per_key: dict[str, dict[str, float]]
    total_p50_ms: float = 0.0
    total_p95_ms: float = 0.0

    def to_json(self) -> dict[str, object]:
        return {
            "per_key": self.per_key,
            "total_p50_ms": round(self.total_p50_ms, 2),
            "total_p95_ms": round(self.total_p95_ms, 2),
        }


def summarize_latency(timings_list: list[dict[str, float]]) -> LatencySummary:
    keys: set[str] = set()
    for t in timings_list:
        keys.update(t)
    per_key: dict[str, dict[str, float]] = {}
    for key in sorted(keys):
        vals = [t[key] for t in timings_list if key in t]
        per_key[key] = {
            "p50_ms": round(percentile(vals, 50), 2),
            "p95_ms": round(percentile(vals, 95), 2),
            "mean_ms": round(sum(vals) / len(vals), 2) if vals else 0.0,
        }
    totals = [t.get("total", 0.0) for t in timings_list]
    return LatencySummary(
        per_key,
        total_p50_ms=percentile(totals, 50),
        total_p95_ms=percentile(totals, 95),
    )


@dataclass(frozen=True, slots=True)
class CostSummary:
    total_usd: float
    per_key: dict[str, float]

    def to_json(self) -> dict[str, object]:
        return {
            "total_usd": round(self.total_usd, 6),
            "per_key": {k: round(v, 6) for k, v in self.per_key.items()},
        }


def summarize_cost(responses: list[SearchResponse]) -> CostSummary | None:
    per_key: dict[str, float] = {}
    for resp in responses:
        if not resp.costs_usd:
            continue
        for key, val in resp.costs_usd.items():
            per_key[key] = per_key.get(key, 0.0) + val
    if not per_key:
        return None
    return CostSummary(sum(per_key.values()), per_key)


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
