"""QA-22 bench run against fake ingest + search (no external network)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import yaml

from ragger_bench import runner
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
    assert outcome.report.router.get("accuracy") == 1.0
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


SECRET = "rgr_test_0123456789abcdef_fake-synthetic-key"


def _authed_stack(corpus: Corpus) -> tuple[Any, str, Path]:
    case = lookup_case()
    golden = GoldenCase.model_validate(case)
    stack = stack_from_corpus(corpus.docs, corpus.pages, [golden])
    stack.state.required_api_key = SECRET
    return stack, stack.start(), _golden_file(corpus, case)


def test_run_sends_api_key_to_ingest_and_search_and_keeps_it_out_of_report(
    corpus: Corpus, monkeypatch: Any
) -> None:
    monkeypatch.setenv("BENCH_TEST_KEY", SECRET)
    stack, url, golden_path = _authed_stack(corpus)
    try:
        outcome = run_benchmark(
            corpus.paths,
            RunConfig(
                backend_url=url, golden_path=golden_path, top_k=5, api_key_env="BENCH_TEST_KEY"
            ),
        )
    finally:
        stack.close()
    assert outcome.exit_code == 0
    assert stack.state.seen_api_keys and set(stack.state.seen_api_keys) == {SECRET}
    for path in (outcome.md_path, outcome.json_path):
        assert SECRET not in path.read_text()
    assert outcome.report.config["api_key_env"] == "BENCH_TEST_KEY"


def test_run_without_key_against_protected_backend_fails_loudly(corpus: Corpus) -> None:
    from ragger_bench.ingest import IngestError

    stack, url, golden_path = _authed_stack(corpus)
    try:
        try:
            outcome = run_benchmark(
                corpus.paths, RunConfig(backend_url=url, golden_path=golden_path, top_k=5)
            )
        except (IngestError, RuntimeError):
            return  # upload rejected with 401: acceptable loud failure
    finally:
        stack.close()
    assert outcome.exit_code == 1


def test_run_rejects_unset_key_variable(corpus: Corpus, monkeypatch: Any) -> None:
    import pytest

    monkeypatch.delenv("BENCH_TEST_KEY", raising=False)
    with pytest.raises(RuntimeError, match="BENCH_TEST_KEY"):
        run_benchmark(
            corpus.paths,
            RunConfig(backend_url="http://127.0.0.1:1", api_key_env="BENCH_TEST_KEY"),
        )


def test_experiment_output_carries_ids_and_scores_only(corpus: Corpus, monkeypatch: Any) -> None:
    case = lookup_case()
    golden_path = _golden_file(corpus, case)
    stack = stack_from_corpus(corpus.docs, corpus.pages, [GoldenCase.model_validate(case)])
    url = stack.start()
    published: list[dict[str, Any]] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "dataset-id"})

    monkeypatch.setattr(
        runner,
        "connection",
        lambda: httpx.Client(base_url="https://lf.test", transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr(runner, "link", lambda *args: published.append(args[5]))
    try:
        run_benchmark(corpus.paths, RunConfig(backend_url=url, golden_path=golden_path, top_k=5))
    finally:
        stack.close()
    (output,) = published
    assert output["results"]
    for result in output["results"]:
        assert set(result) <= {"chunk_id", "doc_id", "page", "rank", "score"}
