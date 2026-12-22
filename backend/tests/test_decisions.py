import httpx
import pytest
from openrouter_mock import decisions_response
from test_qdrant import chunk

from ragger.decisions import (
    P_YES_THRESHOLD,
    OpenRouterDecisions,
    apply_decision_scores,
    filter_with_decisions,
)
from ragger.search import FusedCandidate


def candidate(identifier: str, p_yes_target: float = 0.5):
    c = chunk(identifier)
    from qdrant_client.models import ScoredPoint

    point = ScoredPoint(
        id=str(c.chunk_id),
        version=0,
        score=0.5,
        payload=c.model_dump(mode="json"),
    )
    return FusedCandidate(
        chunk_id=str(c.chunk_id),
        point=point,
        score=0.5,
        bm25=(1, 1.0),
        knn=(1, 0.5),
    )


def test_apply_decision_scores_threshold():
    high = candidate("high")
    low = candidate("low")
    scores = {high.chunk_id: 0.95, low.chunk_id: 0.5}
    survivors, rejected = apply_decision_scores([high, low], scores)
    assert [s.chunk_id for s in survivors] == [high.chunk_id]
    assert len(rejected) == 1
    assert rejected[0].p_yes == pytest.approx(0.5)
    assert P_YES_THRESHOLD == 0.75


@pytest.mark.parametrize("noul", [0.75, 0.8])
def test_threshold_is_inclusive_at_boundary(noul):
    item = candidate("edge")
    survivors, rejected = apply_decision_scores([item], {item.chunk_id: noul})
    assert len(survivors) == 1
    assert rejected == ()


def test_openrouter_scores_candidates():
    calls = []

    def handle(request):
        import json

        body = json.loads(request.content)
        assert body["model"] == "google/gemini-decision-1"
        assert request.url.path.endswith("/api/alpha/decisions")
        calls.append(body)
        return httpx.Response(
            200,
            json=decisions_response(
                body,
                {k: 0.88 for k in body["questions"]},
            ),
        )

    async def run():
        items = [candidate(f"c{i}") for i in range(3)]
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            decider = OpenRouterDecisions(client, "fake")
            scores = await decider.score_candidates("pytanie", items)
            assert len(scores) == 3
            assert all(v == 0.88 for v in scores.values())
            assert len(calls) == 1
            assert set(calls[0]["questions"]) == {i.chunk_id for i in items}

    import asyncio

    asyncio.run(run())


def test_openrouter_batches_more_than_sixteen_questions():
    calls = []

    def handle(request):
        import json

        body = json.loads(request.content)
        calls.append(body)
        return httpx.Response(
            200,
            json=decisions_response(
                body,
                {k: 0.88 for k in body["questions"]},
            ),
        )

    async def run():
        items = [candidate(f"c{i}") for i in range(20)]
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            decider = OpenRouterDecisions(client, "fake")
            scores = await decider.score_candidates("pytanie", items)
            assert len(scores) == 20
            assert len(calls) == 2
            assert len(calls[0]["questions"]) == 16
            assert len(calls[1]["questions"]) == 4

    import asyncio

    asyncio.run(run())


def test_filter_skips_without_api_key():
    async def run():
        decider = OpenRouterDecisions(httpx.AsyncClient(), "")
        fused = [candidate("x")]
        result = await filter_with_decisions(decider, "q", fused)
        assert result.skipped
        assert len(result.survivors) == 1
        assert result.scores == {}

    import asyncio

    asyncio.run(run())


def test_filter_budget_timeout_falls_back(monkeypatch):
    import asyncio
    import time

    async def slow_handle(_request):
        await asyncio.sleep(0.05)
        return httpx.Response(200, json={"answers": {}})

    async def run():
        monkeypatch.setattr("ragger.decisions.DECISION_HARD_LIMIT_MS", 10.0)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(slow_handle)
        ) as client:
            decider = OpenRouterDecisions(client, "fake", timeout=30)
            fused = [candidate("x")]
            started = time.perf_counter()
            result = await filter_with_decisions(decider, "q", fused)
            assert result.skipped
            assert len(result.survivors) == 1
            assert result.scores == {}
            assert (time.perf_counter() - started) < 0.2

    asyncio.run(run())


def test_filter_http_failure_falls_back():
    def handle(_request):
        return httpx.Response(503)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            decider = OpenRouterDecisions(client, "fake")
            fused = [candidate("x")]
            result = await filter_with_decisions(decider, "q", fused)
            assert result.skipped
            assert len(result.survivors) == 1

    import asyncio

    asyncio.run(run())


def test_default_model_is_gemini_decisions():
    """D-140: a client built without an explicit model must call Gemini Decisions."""
    client = OpenRouterDecisions(httpx.AsyncClient(), "k")
    assert client.model == "google/gemini-decision-1"


def test_threshold_from_settings_changes_survivors():
    """D-141: the same P(tak) scores keep more or fewer fragments per threshold."""
    items = [candidate("a"), candidate("b"), candidate("c")]
    scores = {items[0].chunk_id: 0.95, items[1].chunk_id: 0.8, items[2].chunk_id: 0.6}

    def kept(threshold):
        survivors, rejected = apply_decision_scores(items, scores, threshold)
        assert len(survivors) + len(rejected) == 3
        return [s.chunk_id for s in survivors]

    assert kept(0.5) == [i.chunk_id for i in items]
    assert kept(0.75) == [items[0].chunk_id, items[1].chunk_id]
    assert kept(0.9) == [items[0].chunk_id]
    assert kept(1.0) == []
    assert kept(0.0) == [i.chunk_id for i in items]


def test_filter_with_decisions_uses_threshold_argument():
    import asyncio
    import json

    items = [candidate("a"), candidate("b")]

    def handle(request):
        keys = list(json.loads(request.content)["questions"])
        noul = dict(zip(keys, (0.9, 0.6), strict=True))
        return httpx.Response(
            200,
            json={"answers": {k: {"type": "noul", "noul": v} for k, v in noul.items()}},
        )

    async def run(threshold):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as c:
            return await filter_with_decisions(
                OpenRouterDecisions(c, "k"), "q", items, threshold=threshold
            )

    assert len(asyncio.run(run(0.5)).survivors) == 2
    assert len(asyncio.run(run(0.75)).survivors) == 1
    assert len(asyncio.run(run(0.95)).survivors) == 0
