"""QA-06: evidence trail and optional R1 stages in bench output."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ragger_bench.experiments import parse_pipeline
from ragger_bench.fake_api import FakeSearchHit, stack_from_corpus
from ragger_bench.metrics import stages_active
from ragger_bench.models import GoldenCase
from ragger_bench.runner import RunConfig, run_benchmark
from ragger_bench.search import SearchResponse, StageName

from .conftest import Corpus, lookup_case


def _golden_file(corpus: Corpus, case: dict[str, Any]) -> Path:
    path = corpus.write_golden([case], "golden-trail.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["version"] = "golden-trail"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def test_stages_active_includes_decision_and_rerank_when_present() -> None:
    resp = SearchResponse.model_validate(
        {
            "degraded": [],
            "timings_ms": {"gemini_decisions": 1},
            "results": [
                {
                    "rank": 1,
                    "doc_id": "d",
                    "page": 1,
                    "text": "t",
                    "stages": {
                        "bm25": {"rank": 1, "score": 1},
                        "knn": {"rank": 1, "score": 1},
                        "rrf": {"rank": 1, "score": 1},
                        "gemini_decisions": {"p_yes": 0.9},
                        "rerank": {"rank": 2, "score": 0.8},
                    },
                }
            ],
        }
    )
    active = stages_active(resp)
    assert StageName.DECISION in active
    assert StageName.RERANK in active
    skipped = SearchResponse.model_validate(
        {
            "degraded": ["gemini_decisions_skipped"],
            "timings_ms": {"gemini_decisions": 0},
            "results": [],
        }
    )
    assert StageName.DECISION not in stages_active(skipped)


def test_run_report_includes_decision_trail(corpus: Corpus) -> None:
    case = lookup_case()
    golden_path = _golden_file(corpus, case)
    golden = GoldenCase.model_validate(case)
    stack = stack_from_corpus(corpus.docs, corpus.pages, [golden])
    ev = golden.expected_evidence[0]
    stack.state.search_hits = [
        FakeSearchHit(
            query_contains=golden.query[:48],
            doc_uuid=stack.state.uuid_by_manifest[ev.doc],
            evidence=ev,
            decision_p_yes=0.88,
            rerank_rank=1,
        )
    ]
    url = stack.start()
    try:
        outcome = run_benchmark(
            corpus.paths,
            RunConfig(backend_url=url, golden_path=golden_path, top_k=10),
        )
    finally:
        stack.close()
    assert outcome.exit_code == 0
    assert "gemini_decisions" in outcome.report.metrics
    assert "rerank" in outcome.report.metrics
    trail = outcome.report.per_case[0]["evidence_trail"]
    assert trail["gemini_decisions"]["p_decision"] == 0.88
    assert trail["gemini_decisions"]["hit_1"] is True
    assert outcome.report.metrics["bm25"]["mrr"] == 1.0
    assert outcome.report.latency_ms.get("gemini_decisions") == 10.0
    md = outcome.md_path.read_text(encoding="utf-8")
    assert "Metryki deterministyczne (QA-07)" in md
    assert "Ślad dowodu (QA-06)" in md
    assert "p_decision=0.88" in md


def test_saved_drex_max_pipeline_moves_to_gemini_decisions() -> None:
    """D-140: an old `--pipeline` value must keep working with the 3.0.0 API."""
    raw = parse_pipeline('{"decider":"drex_max","stages":{"drex":true,"rerank":false}}')
    assert raw == {"decider": "gemini_decisions", "stages": {"rerank": False}}
