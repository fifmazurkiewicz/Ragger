"""QA-06/07: trail, lejek, MRR, nDCG, Drex precision (offline)."""

from __future__ import annotations

import datetime as dt

from ragger_bench.metrics import (
    drex_filter_precision_for_case,
    evaluate_case_stage,
    ndcg_at_k,
    reciprocal_rank,
    summarize_cost,
    summarize_latency,
)
from ragger_bench.models import DocType, GoldenCase, ManifestEntry
from ragger_bench.search import (
    DrexStage,
    FragmentStages,
    SearchResponse,
    SearchResultFragment,
    StageName,
    StagePos,
)
from ragger_bench.trail import aggregate_funnel, build_evidence_trails


def _case() -> GoldenCase:
    return GoldenCase.model_validate(
        {
            "id": "test-case-01",
            "query": "ile kosztuje wypłata",
            "kind": "table_lookup",
            "expected_evidence": [
                {
                    "doc": "ing-toip",
                    "page": 1,
                    "quote": "Wypłata gotówki",
                }
            ],
            "expected_facts": ["3%"],
            "reference_answer": "opłata",
        }
    )


def _good_frag(rank: int, *, p_yes: float = 0.9) -> SearchResultFragment:
    return SearchResultFragment(
        doc_id="ing-toip",
        page=1,
        text="Wypłata gotówki z bankomatu",
        rank=rank,
        stages=FragmentStages(
            bm25=StagePos(rank=rank),
            knn=StagePos(rank=rank),
            rrf=StagePos(rank=rank),
            drex=DrexStage(p_yes=p_yes),
            rerank=StagePos(rank=1),
        ),
    )


def test_mrr_and_ndcg() -> None:
    assert reciprocal_rank([3]) == 1 / 3
    assert ndcg_at_k([1, 4], 10) > 0.8


def test_drex_filter_precision_rejects_decoy() -> None:
    case = _case()
    good = _good_frag(1, p_yes=0.95)
    bad = SearchResultFragment(
        doc_id="x",
        page=1,
        text="szum",
        rank=2,
        stages=FragmentStages(
            rrf=StagePos(rank=2),
            drex=DrexStage(p_yes=0.1),
        ),
    )
    refs = {
        "ing-toip": ManifestEntry(
            id="ing-toip",
            file="pdf/x.pdf",
            url="https://example.invalid/x.pdf",
            bank="ing",
            type=DocType.TOIP,
            version_date=dt.date(2026, 11, 22),
            sha256="0" * 64,
            pages=2,
        )
    }
    resp = SearchResponse(results=[good], rrf_pool=[good, bad])
    prec = drex_filter_precision_for_case(case, resp, refs, doc_id_map=None)
    assert prec == 1.0


def test_trail_and_funnel() -> None:
    case = _case()
    refs = {
        "ing-toip": ManifestEntry(
            id="ing-toip",
            file="pdf/x.pdf",
            url="https://example.invalid/x.pdf",
            bank="ing",
            type=DocType.TOIP,
            version_date=dt.date(2026, 11, 22),
            sha256="0" * 64,
            pages=2,
        )
    }
    resp = SearchResponse(results=[_good_frag(1)])
    trails = build_evidence_trails(case, resp, refs, doc_id_map=None)
    assert trails[0].points["bm25"].hit
    assert trails[0].points["drex"].p_drex == 0.9
    funnel = aggregate_funnel(trails)
    assert funnel.hits_per_stage["bm25"] == 1
    assert funnel.hits_per_stage["drex"] == 1


def test_latency_and_cost_summaries() -> None:
    lat = summarize_latency([{"total": 10, "drex": 2}, {"total": 20, "drex": 4}])
    assert lat.total_p95_ms >= 10
    cost = summarize_cost(
        [
            SearchResponse(costs_usd={"drex": 0.01}),
            SearchResponse(costs_usd={"drex": 0.02, "rerank": 0.01}),
        ]
    )
    assert cost is not None
    assert cost.total_usd == 0.04


def test_evaluate_rerank_stage() -> None:
    case = _case()
    refs = {
        "ing-toip": ManifestEntry(
            id="ing-toip",
            file="pdf/x.pdf",
            url="https://example.invalid/x.pdf",
            bank="ing",
            type=DocType.TOIP,
            version_date=dt.date(2026, 11, 22),
            sha256="0" * 64,
            pages=2,
        )
    }
    resp = SearchResponse(results=[_good_frag(1)])
    row = evaluate_case_stage(case, resp, StageName.RERANK, refs, doc_id_map=None)
    assert row.hit_at[1] is True
    assert row.mrr > 0
