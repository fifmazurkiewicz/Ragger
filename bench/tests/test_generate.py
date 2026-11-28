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

    def __init__(self, replies: list[str]) -> None:
        self.replies = replies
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
