"""QA-22 bench run against fake ingest + search (no external network)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ragger_bench.fake_api import stack_from_corpus
from ragger_bench.ingest import load_doc_id_map
from ragger_bench.metrics import fragments_for_stage
from ragger_bench.models import GoldenCase
from ragger_bench.runner import RunConfig, run_benchmark
from ragger_bench.search import (
    FragmentStages,
    SearchResponse,
    SearchResultFragment,
    StageName,
    StagePos,
)

from .conftest import Corpus, lookup_case


def _golden_file(corpus: Corpus, case: dict[str, Any]) -> Path:
    path = corpus.write_golden([case], "golden-run.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["version"] = "golden-test"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def test_fragments_sorted_by_stage_rank() -> None:
    frags = [
        SearchResultFragment(
            doc_id="u1",
            page=1,
            text="a",
            rank=2,
            stages=FragmentStages(bm25=StagePos(rank=2), knn=StagePos(rank=1)),
        ),
        SearchResultFragment(
            doc_id="u2",
            page=1,
            text="b",
            rank=1,
            stages=FragmentStages(bm25=StagePos(rank=1), knn=StagePos(rank=3)),
        ),
    ]
    resp = SearchResponse(results=frags)
    bm25 = fragments_for_stage(resp, StageName.BM25)
    assert [f.doc_id for f in bm25] == ["u2", "u1"]
    knn = fragments_for_stage(resp, StageName.KNN)
    assert [f.doc_id for f in knn] == ["u1", "u2"]


def test_run_end_to_end_on_fake_stack(corpus: Corpus) -> None:
    case = lookup_case()
    golden_path = _golden_file(corpus, case)
    golden = GoldenCase.model_validate(case)
    stack = stack_from_corpus(corpus.docs, corpus.pages, [golden])
    url = stack.start()
    try:
        outcome = run_benchmark(
            corpus.paths,
            RunConfig(backend_url=url, golden_path=golden_path, top_k=10),
        )
    finally:
        stack.close()
    assert outcome.exit_code == 0
    assert outcome.report.evaluated_count == 1
    assert outcome.json_path.is_file()
    assert outcome.md_path.is_file()
    rrf = outcome.report.metrics["rrf"]
    assert rrf["hit@1"] == 1.0
    assert outcome.report.funnel is not None
    assert outcome.report.funnel["hits_per_stage"]["drex"] >= 1
    assert outcome.report.latency is not None
    mapping = load_doc_id_map(corpus.paths.corpus_dir / "doc_id_map.yaml")
    assert mapping
    assert any(v == "ing-toip" for v in mapping.values())


def test_run_skip_ingest_reuses_map(corpus: Corpus) -> None:
    case = lookup_case()
    golden_path = _golden_file(corpus, case)
    golden = GoldenCase.model_validate(case)
    stack = stack_from_corpus(corpus.docs, corpus.pages, [golden])
    url = stack.start()
    try:
        first = run_benchmark(
            corpus.paths,
            RunConfig(backend_url=url, golden_path=golden_path, top_k=5),
        )
        second = run_benchmark(
            corpus.paths,
            RunConfig(backend_url=url, golden_path=golden_path, skip_ingest=True, top_k=5),
        )
    finally:
        stack.close()
    assert first.exit_code == 0 and second.exit_code == 0
    assert second.report.unmapped_doc_ids == 0
