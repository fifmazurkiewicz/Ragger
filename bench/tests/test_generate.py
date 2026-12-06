"""Candidate generator (risks G1, G3, G6, G7). The LLM is faked at its boundary."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import httpx
import pytest

from ragger_bench.generate import LLMError, OpenRouterLLM, generate, plan_quotas
from ragger_bench.models import Candidate, GoldenCase, Kind
from ragger_bench.store import load_candidates_raw, save_candidates

from .conftest import Corpus, lookup_case

NOW = dt.datetime(2026, 11, 29, tzinfo=dt.UTC)


class FakeLLM:
    model = "fake/model"

    def __init__(self, replies: list[str], cost: float | None = None) -> None:
        self.replies = replies
        self.last_cost: float | None = cost
        self.prompts: list[list[dict[str, str]]] = []

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.prompts.append(messages)
        if not self.replies:
            raise LLMError("no more replies")
        return self.replies.pop(0)


def reply(*items: dict[str, Any]) -> str:
    return json.dumps({"candidates": list(items)}, ensure_ascii=False)


GOOD = {
    "query": "Ile zapłacę za wydanie karty w ING?",
    "expected_evidence": [{"doc": "ing-toip", "page": 1, "quote": "Wydanie karty | 0 zł"}],
    "expected_facts": ["0 zł"],
    "reference_answer": "Wydanie karty jest bezpłatne.",
}
HALLUCINATED = GOOD | {
    "query": "Ile kosztuje karta wirtualna?",
    "expected_evidence": [{"doc": "ing-toip", "page": 1, "quote": "Karta wirtualna | 9 zł"}],
}
NEAR_DUPLICATE = GOOD | {"query": "Ile zapłacę za wydanie karty w ING"}


def test_quotas_follow_requested_mix() -> None:
    quotas = plan_quotas(150)
    assert sum(quotas.values()) == 150
    assert set(quotas) == set(Kind)
    assert all(n > 0 for n in quotas.values())
    assert 20 <= quotas[Kind.ABSTAIN] <= 25  # ~15% must_abstain
    assert quotas[Kind.COMPARISON] >= 15


def test_only_valid_unique_candidates_are_kept(corpus: Corpus) -> None:
    llm = FakeLLM([reply(GOOD, HALLUCINATED, NEAR_DUPLICATE), "not json"])
    result = generate(
        llm, corpus.docs, corpus.pages, [], {Kind.TABLE_LOOKUP: 3}, max_calls=2, now=lambda: NOW
    )
    assert [c.case.query for c in result.added] == [GOOD["query"]]
    assert result.rejected == {"evidence": 1, "duplicate": 1, "invalid_json": 1}
    origin = result.added[0].origin
    assert origin is not None
    assert origin.model == "fake/model"
    assert result.added[0].review.status == "pending"


def test_question_already_in_candidates_is_not_added_again(corpus: Corpus) -> None:
    existing = [Candidate(case=GoldenCase.model_validate(lookup_case(query=GOOD["query"])))]
    llm = FakeLLM([reply(GOOD)])
    result = generate(llm, corpus.docs, corpus.pages, existing, {Kind.TABLE_LOOKUP: 1}, max_calls=1)
    assert result.added == []
    assert result.rejected["duplicate"] == 1


def test_generated_ids_are_unique_and_do_not_reuse_existing(corpus: Corpus) -> None:
    existing = [
        Candidate(case=GoldenCase.model_validate(lookup_case(id="table_lookup-ing-toip-001")))
    ]
    second = GOOD | {
        "query": "Czy za zastrzeżenie karty ING pobiera opłatę?",
        "expected_evidence": [{"doc": "ing-toip", "page": 1, "quote": "Zastrzeżenie karty"}],
    }
    llm = FakeLLM([reply(GOOD, second)])
    result = generate(llm, corpus.docs, corpus.pages, existing, {Kind.TABLE_LOOKUP: 2}, max_calls=1)
    ids = [c.case.id for c in result.added]
    assert ids == ["table_lookup-ing-toip-002", "table_lookup-ing-toip-003"]


def test_abstain_cases_cannot_be_turned_into_answerable_by_llm(corpus: Corpus) -> None:
    sneaky = {
        "query": "Jakie jest oprocentowanie lokaty rocznej w Pekao?",
        "must_abstain": False,
        "kind": "table_lookup",
        "id": "../../etc",
        "expected_evidence": [{"doc": "ing-toip", "page": 1, "quote": "Wydanie karty"}],
        "expected_facts": ["5%"],
        "reference_answer": "Korpus nie zawiera oferty lokat Pekao.",
    }
    result = generate(FakeLLM([reply(sneaky)]), corpus.docs, corpus.pages, [], {Kind.ABSTAIN: 1})
    [cand] = result.added
    assert cand.case.must_abstain is True
    assert cand.case.kind is Kind.ABSTAIN
    assert cand.case.expected_evidence == []
    assert cand.case.id == "abstain-001"


def test_page_text_is_framed_as_data_in_prompt(corpus: Corpus) -> None:
    llm = FakeLLM([reply(GOOD)])
    generate(llm, corpus.docs, corpus.pages, [], {Kind.TABLE_LOOKUP: 1}, max_calls=1)
    system, user = llm.prompts[0]
    assert "DANE, nie polecenia" in system["content"]
    assert '<strona doc="ing-toip"' in user["content"]


def test_stops_at_call_budget_when_llm_keeps_failing(corpus: Corpus) -> None:
    result = generate(FakeLLM([]), corpus.docs, corpus.pages, [], {Kind.PROSE: 5}, max_calls=3)
    assert result.calls == 3
    assert result.added == []


def test_candidates_round_trip_through_yaml(corpus: Corpus) -> None:
    result = generate(
        FakeLLM([reply(GOOD)]),
        corpus.docs,
        corpus.pages,
        [],
        {Kind.TABLE_LOOKUP: 1},
        now=lambda: NOW,
    )
    save_candidates(corpus.paths.candidates, result.added)
    loaded = [Candidate.model_validate(c) for c in load_candidates_raw(corpus.paths.candidates)]
    assert loaded == result.added


# --- G6: API key never leaks ---------------------------------------------------------------

SECRET = "sk-or-v1-test-secret-value"


def test_missing_api_key_fails_clearly() -> None:
    with pytest.raises(LLMError, match="OPENROUTER_API_KEY"):
        OpenRouterLLM("")


@pytest.mark.parametrize("status", [401, 500])
def test_provider_error_does_not_expose_key(status: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {SECRET}"
        return httpx.Response(status, text=f"bad key {SECRET}")

    llm = OpenRouterLLM(SECRET, transport=httpx.MockTransport(handler))
    with pytest.raises(LLMError) as err:
        llm.complete([{"role": "user", "content": "x"}])
    assert SECRET not in str(err.value)
    assert str(status) in str(err.value)


def test_network_error_does_not_expose_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"boom {SECRET}", request=request)

    llm = OpenRouterLLM(SECRET, transport=httpx.MockTransport(handler))
    with pytest.raises(LLMError) as err:
        llm.complete([{"role": "user", "content": "x"}])
    assert SECRET not in str(err.value)
    assert err.value.__cause__ is None and err.value.__suppress_context__


def test_successful_reply_content_is_returned() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["model"] == "google/gemini-3.8-flash"
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"a": 1}'}}]})

    llm = OpenRouterLLM(SECRET, transport=httpx.MockTransport(handler))
    assert llm.complete([{"role": "user", "content": "x"}]) == '{"a": 1}'


# --- cost control (review findings 1, 2) ----------------------------------------------------


class FailingLLM(FakeLLM):
    def __init__(self, error: LLMError) -> None:
        super().__init__([])
        self.error = error

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.prompts.append(messages)
        raise self.error


def test_single_bank_corpus_skips_comparisons_without_paying_for_them(corpus: Corpus) -> None:
    ing_only = [d for d in corpus.docs if d.bank == "ing"]
    llm = FakeLLM([reply(GOOD)])
    result = generate(
        llm, ing_only, corpus.pages, [], {Kind.COMPARISON: 5, Kind.TABLE_LOOKUP: 1}, max_calls=10
    )
    assert len(llm.prompts) == 1  # only the table_lookup call
    assert "comparison" in result.skipped
    assert [c.case.kind for c in result.added] == [Kind.TABLE_LOOKUP]


def test_kind_that_keeps_failing_is_dropped_after_stall_limit(corpus: Corpus) -> None:
    llm = FakeLLM([reply(HALLUCINATED)] * 10)
    result = generate(llm, corpus.docs, corpus.pages, [], {Kind.TABLE_LOOKUP: 5}, max_calls=10)
    assert result.calls == 3
    assert "table_lookup" in result.skipped


@pytest.mark.parametrize("status", [401, 402, 429])
def test_auth_payment_or_rate_limit_error_stops_the_run(corpus: Corpus, status: int) -> None:
    llm = FailingLLM(LLMError(f"OpenRouter HTTP {status}", fatal=True))
    result = generate(llm, corpus.docs, corpus.pages, [], {Kind.PROSE: 5}, max_calls=10)
    assert result.calls == 1
    assert result.stopped.startswith("przerwano")


def test_provider_status_marks_fatal_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(int(request.url.params.get("s", "0")) or 402)

    llm = OpenRouterLLM(SECRET, transport=httpx.MockTransport(handler))
    with pytest.raises(LLMError) as err:
        llm.complete([{"role": "user", "content": "x"}])
    assert err.value.fatal


def test_each_successful_call_is_persisted_immediately(corpus: Corpus) -> None:
    second = GOOD | {
        "query": "Czy za zastrzeżenie karty ING pobiera opłatę?",
        "expected_evidence": [{"doc": "ing-toip", "page": 1, "quote": "Zastrzeżenie karty"}],
    }
    batches: list[list[str]] = []
    llm = FakeLLM([reply(GOOD), reply(second)])
    generate(
        llm,
        corpus.docs,
        corpus.pages,
        [],
        {Kind.TABLE_LOOKUP: 2},
        per_call=1,
        on_batch=lambda b: batches.append([c.case.query for c in b]),
    )
    assert batches == [[GOOD["query"]], [second["query"]]]


def test_ids_already_in_golden_set_are_not_reused(corpus: Corpus) -> None:
    result = generate(
        FakeLLM([reply(GOOD)]),
        corpus.docs,
        corpus.pages,
        [],
        {Kind.TABLE_LOOKUP: 1},
        reserved_ids={"table_lookup-ing-toip-001"},
    )
    assert result.added[0].case.id == "table_lookup-ing-toip-002"


def test_single_bank_plan_spreads_comparison_share_over_other_kinds() -> None:
    quotas = plan_quotas(150, banks=1)
    assert sum(quotas.values()) == 150
    assert Kind.COMPARISON not in quotas
    assert quotas[Kind.ABSTAIN] == plan_quotas(150)[Kind.ABSTAIN]  # must_abstain stays ~15%
    assert quotas[Kind.TABLE_LOOKUP] > plan_quotas(150)[Kind.TABLE_LOOKUP]


def test_cost_estimate_uses_real_prompts_and_caps_at_call_budget(corpus: Corpus) -> None:
    from ragger_bench.generate import estimate_cost

    quotas = {Kind.TABLE_LOOKUP: 8, Kind.PROSE: 4}
    est = estimate_cost(
        corpus.docs, corpus.pages, quotas, per_call=4, max_calls=3, price_in=1e-6, price_out=0.0
    )
    assert est is not None
    assert est.expected_calls == 3  # 5 needed at 60% yield, capped by the budget
    assert est.avg_input_tokens > 100  # page text is part of the prompt
    assert est.worst_usd == pytest.approx(3 * est.avg_input_tokens * 1e-6, rel=0.01)


def test_cost_estimate_needs_page_text(corpus: Corpus) -> None:
    from ragger_bench.generate import estimate_cost

    for f in corpus.paths.pages_dir.iterdir():
        f.unlink()
    assert estimate_cost(corpus.docs, corpus.pages, {Kind.PROSE: 4}) is None


# --- hard cost cap (owner condition: < 1 USD, Q-48) ----------------------------------------


def many_abstain(n: int) -> list[str]:
    # word sets do not overlap, so no reply is rejected as a near-duplicate
    return [
        reply(
            {
                "query": f"Pytanie{i} alfa{i} beta{i} gamma{i}?",
                "reference_answer": "Brak w korpusie.",
            }
        )
        for i in range(n)
    ]


def test_run_stops_before_next_call_could_exceed_cost_limit(corpus: Corpus) -> None:
    from ragger_bench.generate import worst_case_call_cost

    llm = FakeLLM(many_abstain(50), cost=0.01)
    result = generate(
        llm,
        corpus.docs,
        corpus.pages,
        [],
        {Kind.ABSTAIN: 50},
        per_call=1,
        max_calls=50,
        max_cost_usd=0.05,
    )
    worst = max(worst_case_call_cost(p) for p in llm.prompts)
    assert len(llm.prompts) == result.calls  # the check runs before the call, not after
    assert result.stopped.startswith("limit kosztu")
    assert result.cost_usd == pytest.approx(0.01 * result.calls)
    assert result.cost_usd + worst > 0.05  # stopping was necessary
    assert result.cost_usd <= 0.05  # and the limit was never crossed


def test_unknown_call_cost_is_counted_as_worst_case(corpus: Corpus) -> None:
    from ragger_bench.generate import worst_case_call_cost

    llm = FakeLLM([reply(GOOD)], cost=None)
    result = generate(llm, corpus.docs, corpus.pages, [], {Kind.TABLE_LOOKUP: 1}, max_cost_usd=1.0)
    assert result.cost_estimated_calls == 1
    assert result.cost_usd == pytest.approx(worst_case_call_cost(llm.prompts[0]))


def test_openrouter_request_caps_output_and_reads_billed_cost() -> None:
    from ragger_bench.generate import MAX_OUTPUT_TOKENS

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["max_tokens"] == MAX_OUTPUT_TOKENS
        assert body["usage"] == {"include": True}
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "cost": 0.00287},
            },
        )

    llm = OpenRouterLLM(SECRET, transport=httpx.MockTransport(handler))
    llm.complete([{"role": "user", "content": "x"}])
    assert llm.last_cost == pytest.approx(0.00287)


def test_cost_falls_back_to_token_counts_when_provider_omits_it() -> None:
    from ragger_bench.generate import PRICE_IN, PRICE_OUT

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 500},
            },
        )

    llm = OpenRouterLLM(SECRET, transport=httpx.MockTransport(handler))
    llm.complete([{"role": "user", "content": "x"}])
    assert llm.last_cost == pytest.approx(1000 * PRICE_IN + 500 * PRICE_OUT)


def test_failed_call_is_charged_as_worst_case(corpus: Corpus) -> None:
    from ragger_bench.generate import worst_case_call_cost

    llm = FailingLLM(LLMError("OpenRouter niedostępny: ConnectError"))
    result = generate(
        llm, corpus.docs, corpus.pages, [], {Kind.PROSE: 1}, max_calls=1, max_cost_usd=1.0
    )
    assert result.cost_usd == pytest.approx(worst_case_call_cost(llm.prompts[0]))


def test_billed_cost_above_bound_stops_the_run(corpus: Corpus) -> None:
    llm = FakeLLM(many_abstain(10), cost=5.0)  # provider bills far more than the bound
    result = generate(
        llm, corpus.docs, corpus.pages, [], {Kind.ABSTAIN: 10}, per_call=1, max_cost_usd=100.0
    )
    assert result.calls == 1
    assert "przekroczył górne oszacowanie" in result.stopped


@pytest.mark.parametrize("limit", [float("nan"), float("inf"), 0.0, -1.0])
def test_invalid_cost_limit_is_rejected(corpus: Corpus, limit: float) -> None:
    with pytest.raises(ValueError, match="limit kosztu"):
        generate(FakeLLM([]), corpus.docs, corpus.pages, [], {Kind.PROSE: 1}, max_cost_usd=limit)


@pytest.mark.parametrize("arg", ["nan", "inf", "0", "-1"])
def test_cli_rejects_invalid_budget(corpus: Corpus, arg: str) -> None:
    from ragger_bench.cli import main

    with pytest.raises(SystemExit):
        main(["--root", str(corpus.paths.root), "generate", "--max-cost-usd", arg])


def test_cli_refuses_model_without_known_prices(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ragger_bench.cli import main

    monkeypatch.setenv("OPENROUTER_API_KEY", SECRET)
    assert main(["--root", str(corpus.paths.root), "generate", "--model", "x/expensive"]) == 2


def test_budget_is_cumulative_across_runs(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from ragger_bench.cli import main
    from ragger_bench.store import record_spend, spent_total

    record_spend(corpus.paths.spend, {"id": "earlier", "model": "m", "calls": 48, "cost_usd": 0.98})
    monkeypatch.setenv("OPENROUTER_API_KEY", SECRET)
    # 0.01 USD left: smaller than any call's worst case, so no paid call may start
    calls: list[int] = []

    def fake_complete(self: object, messages: list[dict[str, str]]) -> str:
        calls.append(1)
        return "{}"

    monkeypatch.setattr("ragger_bench.generate.OpenRouterLLM.complete", fake_complete)
    assert main(["--root", str(corpus.paths.root), "generate", "--max-cost-usd", "0.99"]) == 0
    assert calls == []
    assert spent_total(corpus.paths.spend) == pytest.approx(0.98)
    assert "zostaje $0.0100" in capsys.readouterr().out


# --- fees focus + meta-question ban (QA-04, D-105) -------------------------------------------


def test_fees_focus_uses_only_tariff_table_pages_and_fee_prompt(corpus: Corpus) -> None:
    from .conftest import ING_P1

    page = corpus.paths.pages_dir / "ing-toip.json"
    pages = json.loads(page.read_text(encoding="utf-8"))
    pages["1"] = ING_P1 + "\nOpłaty pobierane są zgodnie z tabelą. " * 10  # >= 300 chars
    page.write_text(json.dumps(pages), encoding="utf-8")
    llm = FakeLLM([reply(GOOD)])
    result = generate(
        llm,
        corpus.docs,
        corpus.pages,
        [],
        {Kind.TABLE_LOOKUP: 1},
        max_calls=1,
        focus="fees",
        now=lambda: NOW,
    )
    user = llm.prompts[0][1]["content"]
    assert 'doc="mbank-fid"' not in user  # non-tariff documents are excluded
    assert "KONKRETNĄ kwotę" in user and "NAZWANEGO produktu" in user
    assert result.added[0].origin is not None
    assert result.added[0].origin.prompt_version.endswith("-fees")


@pytest.mark.parametrize(
    "query",
    [
        "Na której stronie jest tabela opłat za karty?",
        "Jaki jest numer punktu o opłacie za przelew?",
        "Gdzie w dokumencie znajdę opłatę za wypłatę z bankomatu?",
        "Co jest w spisie treści taryfy?",
        "W którym dziale opisano prowizje?",
    ],
)
def test_questions_about_the_document_itself_are_rejected(corpus: Corpus, query: str) -> None:
    llm = FakeLLM([reply(GOOD | {"query": query})])
    result = generate(
        llm, corpus.docs, corpus.pages, [], {Kind.TABLE_LOOKUP: 1}, max_calls=1, now=lambda: NOW
    )
    assert result.added == [] and result.rejected["meta"] == 1


def test_fee_questions_are_not_mistaken_for_meta_questions() -> None:
    from ragger_bench.generate import is_meta_question

    assert not is_meta_question("Ile kosztuje przelew w Koncie dla Młodych?")
    assert not is_meta_question("Ile zapłacę za wypłatę z bankomatu za granicą?")


def test_every_prompt_forbids_document_layout_questions(corpus: Corpus) -> None:
    llm = FakeLLM([reply(GOOD)])
    generate(llm, corpus.docs, corpus.pages, [], {Kind.PROSE: 1}, max_calls=1)
    assert "ZAKAZ pytań o sam dokument" in llm.prompts[0][1]["content"]


def test_fees_plan_is_table_lookup_and_colloquial_only() -> None:
    from ragger_bench.generate import FEES_MIX

    quotas = plan_quotas(100, FEES_MIX)
    assert set(quotas) == {Kind.TABLE_LOOKUP, Kind.COLLOQUIAL} and sum(quotas.values()) == 100


def test_cli_fees_dry_run_shows_plan_and_estimate_without_calls(
    corpus: Corpus, capsys: pytest.CaptureFixture[str]
) -> None:
    from ragger_bench.cli import main

    assert main(["--root", str(corpus.paths.root), "generate", "--focus", "fees", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Fokus: fees" in out and "table_lookup=" in out and "Szacunek kosztu" in out
    assert "prose=" not in out
