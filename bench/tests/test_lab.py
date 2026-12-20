"""RG-experiments-runner: planning, budget, statistics, `experiment-run.v1` output.
Expected behavior from docs/eval/experiments-lab.md, not from the implementation."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path
from typing import Any

import httpx
import pytest

from ragger_bench import lab
from ragger_bench.cli import main
from ragger_bench.fake_api import stack_from_corpus
from ragger_bench.ingest import ingest_manifest_corpus
from ragger_bench.lab import (
    BackendHandle,
    Budget,
    BudgetExceeded,
    LabConfig,
    LabRun,
    bootstrap_ci,
    compare,
    ids_hash,
    plan_configs,
    run_lab,
    select_subset,
    summarize,
)
from ragger_bench.lab_stack import StackError, assert_own_ports
from ragger_bench.models import GoldenCase

from .conftest import Corpus, abstain_case, lookup_case

EXAMPLE = Path(__file__).parents[2] / "docs/eval/experiments-lab-example.json"


def cases(n: int = 40) -> list[GoldenCase]:
    kinds = ["table_lookup", "colloquial", "prose", "table_lookup"]
    out = []
    for i in range(n):
        raw = lookup_case(id=f"c{i:03d}", kind=kinds[i % 4])
        out.append(GoldenCase.model_validate(raw))
    out += [
        GoldenCase.model_validate(abstain_case(id=f"a{i}", query=f"brak {i}?")) for i in range(6)
    ]
    return out


# --- planning ---------------------------------------------------------------------


def test_default_plan_is_nine_configs_with_baseline_first() -> None:
    plan = plan_configs()
    assert len(plan) == 9
    assert plan[0].config_id == "c1500-k5"
    assert {c.chunk_max_chars for c in plan if c.top_k == 5} == {600, 1000, 1500, 2200}
    assert {c.top_k for c in plan if c.chunk_max_chars == 1500} == {1, 3, 5, 8, 12, 20}


def test_full_grid_is_every_combination_once() -> None:
    plan = plan_configs(grid=True)
    assert len(plan) == 24 and len({c.config_id for c in plan}) == 24


def test_lab_core_is_small_stratified_deterministic() -> None:
    all_cases = cases()
    core = select_subset(all_cases, "lab-core")
    assert 20 <= len(core) <= 30
    assert [c.id for c in core] == [c.id for c in select_subset(all_cases, "lab-core")]
    assert {c.kind for c in core} >= {"table_lookup", "colloquial", "prose"}
    assert ids_hash(core) == ids_hash(list(reversed(core)))  # order independent
    assert all(c.must_abstain for c in select_subset(all_cases, "abstain"))
    with pytest.raises(ValueError):
        select_subset(all_cases, "nope")


# --- budget -----------------------------------------------------------------------


def test_budget_aborts_before_the_call_that_would_exceed_the_limit() -> None:
    budget = Budget(max_cost_usd=0.05, unit_cost_usd=0.02)
    budget.before_call()
    budget.before_call()
    with pytest.raises(BudgetExceeded):
        budget.before_call()  # 0.04 spent + 0.02 would pass 0.05
    assert budget.calls == 2 and budget.final() == 0.04


def test_account_counter_is_reported_but_enforces_only_when_strict() -> None:
    class Meter:
        def spent_usd(self) -> float:
            return 0.5  # other sessions' traffic also lands on the shared account

    lax = Budget(max_cost_usd=0.1, unit_cost_usd=0.001, meter=Meter())
    lax.before_call()  # the estimate alone decides
    assert lax.final() == 0.001 and lax.measured_delta() == 0.5
    strict = Budget(max_cost_usd=0.1, unit_cost_usd=0.001, meter=Meter(), strict_meter=True)
    with pytest.raises(BudgetExceeded):
        strict.before_call()


def test_an_answer_call_weighs_more_than_a_search() -> None:
    budget = Budget(max_cost_usd=0.1, unit_cost_usd=0.01)
    budget.before_call(lab.ANSWER_WEIGHT)
    assert budget.final() == 0.04 and budget.calls == 1


def test_spread_is_even_deterministic_and_bounded() -> None:
    many = cases(40)
    pick = lab.spread(many, 8)
    assert len(pick) == 8 and pick == lab.spread(many, 8)
    assert lab.spread(many, None) == lab.spread(many, 1000) == sorted(many, key=lambda c: c.id)


# --- statistics -------------------------------------------------------------------


def test_comparison_reliability_needs_enough_pairs_and_an_interval_excluding_zero() -> None:
    ids = [f"c{i}" for i in range(40)]
    hits = {
        "base": {i: 0.0 for i in ids},
        "better": {i: 1.0 for i in ids},
        "same": {i: 0.0 for i in ids},
        "few": {i: 1.0 for i in ids[:10]},
    }
    by_id = {c["config_id"]: c for c in compare(hits, "base")}
    assert by_id["better"]["delta"] == 1.0 and by_id["better"]["reliable"] is True
    assert by_id["same"]["reliable"] is False  # interval contains 0
    assert by_id["few"]["n_pairs"] == 10 and by_id["few"]["reliable"] is False
    assert bootstrap_ci([1.0, 0.0, 1.0, 0.0]) == bootstrap_ci([1.0, 0.0, 1.0, 0.0])


def test_degraded_and_failed_cases_are_excluded_from_aggregates() -> None:
    def row(**kw: Any) -> dict[str, Any]:
        base = {
            "case_id": "x", "kind": "prose", "must_abstain": False, "latency_ms": 100.0,
            "stage_ms": {"total": 100.0}, "degraded": [], "error_code": None,
            "context_chars": 10, "hit": True, "recall": 1.0, "mrr": 1.0,
            "ndcg_at_10": 1.0, "abstained": False,
        }  # fmt: skip
        return {**base, **kw}

    rows = [
        row(),
        row(hit=False, recall=0.0, mrr=0.0, ndcg_at_10=0.0),
        row(degraded=["rerank_skipped"], latency_ms=9000.0),
        row(error_code="rate_limited", hit=None),
        row(must_abstain=True, abstained=True, hit=None),
    ]
    s = summarize(rows, 5)
    assert (s["n_cases"], s["n_scored"], s["n_degraded"], s["n_errors"]) == (5, 2, 1, 1)
    assert s["quality"]["hit_at_k"] == 0.5
    assert s["quality"]["abstain_correct"] == 1.0
    assert s["latency_ms"]["p95"] <= 100.0  # the 9 s degraded call does not pollute


# --- safety -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "backend,qdrant",
    [
        (8000, "http://127.0.0.1:18333"),
        (5175, "http://127.0.0.1:18333"),
        (28000, "http://127.0.0.1:6333"),
        (28000, "http://127.0.0.1:16333"),  # isolated cursor stack
        (18000, "http://127.0.0.1:26333"),
    ],
)
def test_shared_stack_ports_are_refused(backend: int, qdrant: str) -> None:
    with pytest.raises(StackError):
        assert_own_ports(backend_port=backend, qdrant_url=qdrant)
    assert_own_ports(backend_port=28000, qdrant_url="http://127.0.0.1:26333")


def test_cli_dry_run_plans_but_a_paid_run_needs_approval_and_own_qdrant(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    import yaml

    golden = tmp_path / "golden"
    golden.mkdir()
    (golden / "golden-v1.yaml").write_text(
        yaml.safe_dump({"version": "t", "cases": [lookup_case(), abstain_case()]},
                       allow_unicode=True),
        encoding="utf-8",
    )  # fmt: skip
    base = ["--root", str(tmp_path), "lab", "--subset", "all"]
    assert main([*base, "--dry-run", "--unit-cost-usd", "0.002"]) == 0
    plan = json.loads(capsys.readouterr().out)["plan"]
    assert plan["configs"] == 9 and plan["estimated_usd"] == round(plan["calls"] * 0.002, 4)
    assert main(base) == 2  # no --approve-cost-usd: nothing is spent
    assert "approve-cost-usd" in capsys.readouterr().err
    paid = [*base, "--unit-cost-usd", "0.002"]
    assert main([*paid, "--approve-cost-usd", "0.01"]) == 2  # estimate above the approval
    assert "szacunek" in capsys.readouterr().err
    assert main([*paid, "--approve-cost-usd", "5"]) == 2  # no own Qdrant given
    assert "Qdrant" in capsys.readouterr().err


# --- end to end on the fake stack ---------------------------------------------------


def test_run_writes_experiment_run_v1_readable_by_the_ui(
    corpus: Corpus, tmp_path: Path
) -> None:
    golden = [GoldenCase.model_validate(lookup_case())]
    stack = stack_from_corpus(corpus.docs, corpus.pages, golden)
    url = stack.start()
    try:
        mapping = ingest_manifest_corpus(url, corpus.docs, corpus.paths.corpus_dir)
        made: list[int] = []

        def backend_for(chunk: int) -> BackendHandle:
            made.append(chunk)
            client = httpx.Client(base_url=url, timeout=30)
            return BackendHandle(
                client=client,
                collection=f"ragger_exp_test_c{chunk}",
                doc_map=lambda u: mapping.get(u),
                ingest={"chunks_total": 3, "chars_p50": 100, "chars_p95": 200, "seconds": 0.1},
                close=client.close,
            )

        budget = Budget(max_cost_usd=1.0, unit_cost_usd=0.001)
        run = LabRun(
            run_id="r1", git_sha="abc", phase="retrieval", golden_file="g.yaml",
            golden_version="golden-test", n_total=1, subset="all", subset_hash=ids_hash(golden),
            baseline_id="c1500-k5", budget=budget, created_at="2026-12-19T12:00:00Z",
        )  # fmt: skip
        out = tmp_path / "lab" / "r1.json"
        configs = [LabConfig(1500, 5), LabConfig(600, 5), LabConfig(1500, 1)]
        payload = run_lab(
            run=run, configs=configs, cases=golden, refs=corpus.refs,
            backend_for=backend_for, pipeline=None, repeats=2, out_path=out,
        )  # fmt: skip
    finally:
        stack.close()
    assert made == [600, 1500]  # one backend per chunk size, not per config
    assert json.loads(out.read_text()) == payload
    example = json.loads(EXAMPLE.read_text())
    assert set(example) <= set(payload)
    assert set(example["golden"]) == set(payload["golden"])
    assert set(example["budget"]) <= set(payload["budget"])
    cfg, ex_cfg = payload["configs"][0], example["configs"][0]
    assert set(ex_cfg) == set(cfg)
    assert set(ex_cfg["summary"]) <= set(cfg["summary"])
    assert set(ex_cfg["summary"]["quality"]) <= set(cfg["summary"]["quality"])
    assert set(ex_cfg["cases"][0]) <= set(cfg["cases"][0])
    assert payload["schema"] == "experiment-run.v1" and payload["phase"] == "retrieval"
    assert {c["config_id"] for c in payload["configs"]} == {"c600-k5", "c1500-k5", "c1500-k1"}
    base = next(c for c in payload["configs"] if c["config_id"] == "c1500-k5")
    assert base["summary"]["quality"]["hit_at_k"] == 1.0
    assert base["cases"][0]["returned_chunk_ids"] is not None

    def keys(node: Any) -> Generator[str, None, None]:
        if isinstance(node, dict):
            for k, v in node.items():
                yield k
                yield from keys(v)
        elif isinstance(node, list):
            for v in node:
                yield from keys(v)

    assert "text" not in set(keys(payload["configs"]))  # ids and numbers, no passages
    assert payload["budget"]["calls"] > 0 and payload["budget"]["aborted"] is False
    assert any(c["config_id"] == "c600-k5" for c in payload["comparisons"])


def test_budget_abort_keeps_partial_results(corpus: Corpus, tmp_path: Path) -> None:
    golden = [GoldenCase.model_validate(lookup_case())]
    stack = stack_from_corpus(corpus.docs, corpus.pages, golden)
    url = stack.start()
    try:
        mapping = ingest_manifest_corpus(url, corpus.docs, corpus.paths.corpus_dir)
        client = httpx.Client(base_url=url, timeout=30)
        handle = BackendHandle(client, "c", lambda u: mapping.get(u), {}, client.close)
        budget = Budget(max_cost_usd=0.0035, unit_cost_usd=0.001)  # 3 calls fit
        run = LabRun(
            run_id="r2", git_sha="", phase="retrieval", golden_file="g", golden_version="v",
            n_total=1, subset="all", subset_hash="h", baseline_id="c1500-k5", budget=budget,
        )  # fmt: skip
        out = tmp_path / "r2.json"
        payload = run_lab(
            run=run, configs=[LabConfig(1500, 5), LabConfig(1500, 3)], cases=golden,
            refs=corpus.refs, backend_for=lambda _c: handle, pipeline=None, repeats=3,
            out_path=out,
        )  # fmt: skip
    finally:
        stack.close()
    assert payload["budget"]["aborted"] is True and payload["budget"]["abort_reason"]
    assert out.is_file() and "przerwano" in " ".join(payload["warnings"])


# --- answer phase -----------------------------------------------------------------


def test_answer_case_scores_facts_citations_abstention_and_ttft() -> None:
    case = GoldenCase.model_validate(lookup_case())
    sse = (
        "event: fragments\ndata: {}\n\n"
        'event: token\ndata: {"text":"3%"}\n\n'
        'event: answer\ndata: {"text":"Opłata to 3% wartości, min. 10 zł [1]","abstain":false,'
        '"sources":[{"citation":1,"doc_id":"u1","page":1}]}\n\n'
        'event: done\ndata: {"trace_id":"t"}\n\n'
    )
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text=sse)),
        base_url="http://t",
    )
    row = lab.run_answer_case(
        client, case, LabConfig(1500, 5), pipeline=None,
        budget=Budget(max_cost_usd=1, unit_cost_usd=0.01),
        doc_map=lambda u: {"u1": "ing-toip"}.get(u),
    )  # fmt: skip
    a = row["answer"]
    assert a["fact_hit"] is True and a["citation_hit"] is True and a["abstained"] is False
    assert a["ttft_ms"] is not None and a["total_ms"] >= a["ttft_ms"]
    wrong = lab.summarize_answers([row])
    assert wrong["answer_fact_hit"] == 1.0 and wrong["n_answers"] == 1
