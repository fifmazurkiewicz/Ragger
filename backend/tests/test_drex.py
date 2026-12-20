import httpx
import pytest
from openrouter_mock import decisions_response
from test_qdrant import chunk

from ragger.drex import (
    P_YES_THRESHOLD,
    OpenRouterDrexNoul,
    apply_drex_scores,
    filter_with_drex,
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


def test_apply_drex_scores_threshold():
    high = candidate("high")
    low = candidate("low")
    scores = {high.chunk_id: 0.95, low.chunk_id: 0.5}
    survivors, rejected = apply_drex_scores([high, low], scores)
    assert [s.chunk_id for s in survivors] == [high.chunk_id]
    assert len(rejected) == 1
    assert rejected[0].p_yes == pytest.approx(0.5)
    assert P_YES_THRESHOLD == 0.75


@pytest.mark.parametrize("noul", [0.75, 0.8])
def test_threshold_is_inclusive_at_boundary(noul):
    item = candidate("edge")
    survivors, rejected = apply_drex_scores([item], {item.chunk_id: noul})
    assert len(survivors) == 1
    assert rejected == ()


def test_openrouter_drex_scores_candidates():
    calls = []

    def handle(request):
        import json

        body = json.loads(request.content)
        assert body["model"] == "nace-ai/drex-max-v2"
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
            drex = OpenRouterDrexNoul(client, "fake")
            scores = await drex.score_candidates("pytanie", items)
            assert len(scores) == 3
            assert all(v == 0.88 for v in scores.values())
            assert len(calls) == 1
            assert set(calls[0]["questions"]) == {i.chunk_id for i in items}

    import asyncio

    asyncio.run(run())


def test_openrouter_drex_batches_more_than_sixteen_questions():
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
            drex = OpenRouterDrexNoul(client, "fake")
            scores = await drex.score_candidates("pytanie", items)
            assert len(scores) == 20
            assert len(calls) == 2
            assert len(calls[0]["questions"]) == 16
            assert len(calls[1]["questions"]) == 4

    import asyncio

    asyncio.run(run())


def test_filter_skips_without_api_key():
    async def run():
        drex = OpenRouterDrexNoul(httpx.AsyncClient(), "")
        fused = [candidate("x")]
        result = await filter_with_drex(drex, "q", fused)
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
        monkeypatch.setattr("ragger.drex.DECISION_HARD_LIMIT_MS", 10.0)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(slow_handle)
        ) as client:
            drex = OpenRouterDrexNoul(client, "fake", timeout=30)
            fused = [candidate("x")]
            started = time.perf_counter()
            result = await filter_with_drex(drex, "q", fused)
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
            drex = OpenRouterDrexNoul(client, "fake")
            fused = [candidate("x")]
            result = await filter_with_drex(drex, "q", fused)
            assert result.skipped
            assert len(result.survivors) == 1

    import asyncio

    asyncio.run(run())


def test_default_model_is_not_the_retired_drex_max_id():
    """OpenRouter retired `nace-ai/drex-max` (HTTP 404 on every call, so every search
    degraded with decision_skip_reason=http_404); the default must be the v2 id."""
    from ragger import drex

    assert drex.MODEL == "nace-ai/drex-max-v2"
    assert drex.OpenRouterDrexNoul(httpx.AsyncClient(), "k").model == drex.MODEL
