"""RT-03 router metrics."""

from ragger_bench.models import GoldenCase
from ragger_bench.router_metrics import aggregate_router, evaluate_router_case
from ragger_bench.search import SearchResponse

from .conftest import lookup_case


def test_evaluate_router_case_match() -> None:
    case = GoldenCase.model_validate(lookup_case(query_class="retrieve"))
    resp = SearchResponse(query_class="retrieve")
    row = evaluate_router_case(case, resp)
    assert row.match is True


def test_aggregate_router_accuracy() -> None:
    case = GoldenCase.model_validate(lookup_case(query_class="retrieve"))
    case_refuse = GoldenCase.model_validate(
        lookup_case(
            id="refuse-hej-001",
            query="Cześć!",
            query_class="refuse",
            kind="colloquial",
        )
    )
    outcomes = [
        evaluate_router_case(case, SearchResponse(query_class="retrieve")),
        evaluate_router_case(case_refuse, SearchResponse(query_class="refuse")),
        evaluate_router_case(case_refuse, SearchResponse(query_class="retrieve")),
    ]
    agg = aggregate_router(outcomes)
    assert agg["labeled"] == 3
    assert agg["correct"] == 2
    assert agg["accuracy"] == round(2 / 3, 4)
    assert len(agg["mismatches"]) == 1
