"""Decision stage (Gemini Decisions): every skip carries a reason code."""

from __future__ import annotations

import asyncio
import logging

import httpx
import pytest
from test_decisions import candidate

from ragger import decisions as decisions_mod
from ragger.decisions import (
    OpenRouterDecisions,
    describe_skip_reason,
    filter_with_decisions,
)

QUERY = "tajne pytanie klienta o opłaty"
SECRET = "provider-private-text"


def _answers(keys, noul=0.9):
    return {k: {"type": "noul", "noul": noul} for k in keys}


def _run(handler, *, key="k", model="google/gemini-decision-1", budget=None):
    async def go():
        items = [candidate(str(i)) for i in range(3)]
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            d = OpenRouterDecisions(c, key, model=model)
            return await filter_with_decisions(d, QUERY, items)

    return asyncio.run(go())


def _ok_body(request, **extra):
    import json

    questions = json.loads(request.content)["questions"]
    return {"answers": _answers(questions), **extra}


@pytest.mark.parametrize(
    ("handler", "reason"),
    [
        (lambda r: httpx.Response(429, json={"error": SECRET}), "http_429"),
        (lambda r: httpx.Response(503, text=SECRET), "http_503"),
        (lambda r: httpx.Response(401, text=SECRET), "http_401"),
        (lambda r: (_ for _ in ()).throw(httpx.ReadTimeout(SECRET)), "timeout"),
        (lambda r: (_ for _ in ()).throw(httpx.ConnectError(SECRET)), "network"),
        (lambda r: httpx.Response(200, text="<html>" + SECRET), "invalid_json"),
        (
            lambda r: httpx.Response(
                200,
                json=_ok_body(
                    r,
                    usage={"completion_tokens_details": {"reasoning_tokens": 12}},
                ),
            ),
            "reasoning_tokens",
        ),
        (lambda r: httpx.Response(200, json={"answers": {}}), "bad_answer"),
        (lambda r: httpx.Response(200, json={}), "bad_answer"),
        (
            lambda r: httpx.Response(
                200,
                json={
                    "answers": {
                        k: {"type": "noul", "noul": "high"}
                        for k in __import__("json").loads(r.content)["questions"]
                    }
                },
            ),
            "bad_answer",
        ),
    ],
    ids=[
        "429",
        "503",
        "401",
        "timeout",
        "network",
        "invalid_json",
        "reasoning_tokens",
        "missing_answers",
        "no_answers_key",
        "non_numeric",
    ],
)
def test_each_failure_is_skipped_with_its_reason_and_logged_without_content(
    handler, reason, caplog
):
    with caplog.at_level(logging.WARNING, logger="ragger.decisions"):
        result = _run(handler)
    assert result.skipped and result.skip_reason == reason
    assert len(result.survivors) == 3  # fallback keeps every candidate
    text = " ".join(r.getMessage() for r in caplog.records)
    assert f"reason={reason}" in text and "google/gemini-decision-1" in text
    assert QUERY not in text and SECRET not in text


def test_success_is_not_skipped():
    result = _run(lambda r: httpx.Response(200, json=_ok_body(r)))
    assert not result.skipped and result.skip_reason is None


def test_missing_api_key_reason():
    async def go():
        async with httpx.AsyncClient() as c:
            return await filter_with_decisions(
                OpenRouterDecisions(c, ""), QUERY, [candidate("a")]
            )

    assert asyncio.run(go()).skip_reason == "no_api_key"


def test_hard_limit_timeout_reason_and_log(monkeypatch, caplog):
    monkeypatch.setattr(decisions_mod, "DECISION_HARD_LIMIT_MS", 20.0)

    async def slow(request):  # noqa: ANN001
        await asyncio.sleep(0.5)
        return httpx.Response(200, json=_ok_body(request))

    with caplog.at_level(logging.WARNING, logger="ragger.decisions"):
        result = _run(slow)
    assert result.skip_reason == "timeout"
    assert "reason=timeout" in " ".join(r.getMessage() for r in caplog.records)


def test_cost_budget_reason(monkeypatch):
    monkeypatch.setattr(decisions_mod, "DECISION_COST_BUDGET_USD", 0.0)
    result = _run(lambda r: httpx.Response(200, json=_ok_body(r, usage={"cost": 0.01})))
    assert result.skip_reason == "cost_budget"


@pytest.mark.parametrize(
    ("code", "text"),
    [
        ("http_429", "limit dostawcy (HTTP 429)"),
        ("http_500", "błąd dostawcy (HTTP 500)"),
        ("timeout", "przekroczony twardy limit 15 s"),
        ("reasoning_tokens", "model zwrócił tokeny rozumowania (niedozwolone)"),
        ("bad_answer", "niepełna odpowiedź dostawcy"),
        ("no_api_key", "brak klucza API"),
        (None, "błąd dostawcy"),
    ],
)
def test_reason_text_for_the_ui(code, text):
    assert describe_skip_reason(code) == text


def test_gemini_skip_reason_reaches_stage_event_and_debug_trace(tmp_path, monkeypatch):
    """What the owner sees: banner reason (stage event) + trace code, not a bare
    "skipped"."""
    import json

    from fastapi.testclient import TestClient

    from ragger.main import create_app
    from ragger.search import Retrieval

    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    transport = httpx.MockTransport(lambda r: httpx.Response(429, text=SECRET))

    class Pipeline:
        reranker = None

        def __init__(self, client):  # noqa: ANN001
            self.decisions = OpenRouterDecisions(client, "k")

        async def retrieve(self, *args, **_):  # noqa: ANN002
            return Retrieval([candidate("a").point], [], [])

    with TestClient(create_app()) as client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(client)
        client.app.state.search = Pipeline(httpx.AsyncClient(transport=transport))
        body = {"query": QUERY, "pipeline": {"decider": "gemini_decisions"}}
        response = client.post(
            "/v1/search?debug=true",
            json=body,
            headers={"Accept": "text/event-stream"},
        )
    frames = [f for f in response.text.split("\n\n") if f.strip()]
    stages = [
        json.loads(f.split("data: ", 1)[1])
        for f in frames
        if f.startswith("event: stage")
    ]
    gemini = next(s for s in stages if s["stage"] == "gemini_decisions")
    assert gemini["status"] == "error"
    assert gemini["reason"] == "limit dostawcy (HTTP 429)"
    result = json.loads(
        next(f for f in frames if f.startswith("event: result")).split("data: ", 1)[1]
    )
    assert result["trace"]["decision_skip_reason"] == "http_429"
    assert "gemini_decisions_skipped" in result["degraded"]
    assert SECRET not in response.text


# ---- D-128: soft 5 s budget, hard limit, one 429 retry ---------------------------


def _scripted(statuses, *, delay=0.0):
    """Handler answering `statuses` in order (429 carries a "retry in" hint)."""
    calls: list[int] = []

    async def handler(request):  # noqa: ANN001
        calls.append(1)
        if delay:
            await asyncio.sleep(delay)
        status = statuses[min(len(calls), len(statuses)) - 1]
        if status == 429:
            return httpx.Response(
                429, text='{"error":"Rate limit. Please retry in 0.05s."}'
            )
        return httpx.Response(200, json=_ok_body(request))

    return handler, calls


def test_slow_answer_past_soft_budget_is_used_and_flagged(monkeypatch):
    monkeypatch.setattr(decisions_mod, "DECISION_SOFT_BUDGET_MS", 30.0)  # "5 s", scaled
    handler, _ = _scripted([200], delay=0.12)  # "7 s": past soft, before hard
    result = _run(handler)
    assert not result.skipped and result.skip_reason is None
    assert result.soft_budget_exceeded is True
    assert len(result.scores) == 3 and len(result.survivors) == 3


def test_fast_answer_is_not_flagged():
    handler, _ = _scripted([200])
    assert _run(handler).soft_budget_exceeded is False


def test_429_then_200_retries_once_and_reports_the_wait():
    handler, calls = _scripted([429, 200])
    result = _run(handler)
    assert not result.skipped and len(calls) == 2
    assert result.retry_after_s == pytest.approx(0.05)


def test_429_twice_is_skipped_as_provider_limit_after_one_retry(caplog):
    handler, calls = _scripted([429, 429, 200])
    with caplog.at_level(logging.WARNING, logger="ragger.decisions"):
        result = _run(handler)
    assert result.skipped and result.skip_reason == "http_429"
    assert len(calls) == 2  # exactly one retry
    assert result.retry_after_s == pytest.approx(0.05)


def test_429_without_a_retry_hint_is_not_retried():
    calls = []

    def handler(request):  # noqa: ANN001
        calls.append(1)
        return httpx.Response(429, text="slow down")

    result = _run(handler)
    assert result.skip_reason == "http_429" and len(calls) == 1


def test_429_hint_that_does_not_fit_the_hard_limit_is_not_waited(monkeypatch):
    monkeypatch.setattr(decisions_mod, "DECISION_HARD_LIMIT_MS", 40.0)
    handler, calls = _scripted([429, 200])  # hint 0.05 s > 0.04 s limit
    result = _run(handler)
    assert result.skip_reason == "http_429" and len(calls) == 1


def test_past_the_hard_limit_is_skipped_as_timeout(monkeypatch):
    monkeypatch.setattr(decisions_mod, "DECISION_HARD_LIMIT_MS", 40.0)  # "15 s", scaled
    handler, _ = _scripted([200], delay=0.3)
    result = _run(handler)
    assert result.skipped and result.skip_reason == "timeout"
    assert result.soft_budget_exceeded is True and len(result.survivors) == 3


def test_stage_event_carries_soft_budget_flag_and_retry(tmp_path, monkeypatch):
    import json

    from fastapi.testclient import TestClient

    from ragger.main import create_app
    from ragger.search import Retrieval

    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(decisions_mod, "DECISION_SOFT_BUDGET_MS", 30.0)
    handler, _ = _scripted([429, 200], delay=0.05)

    class Pipeline:
        reranker = None

        def __init__(self, client):  # noqa: ANN001
            self.decisions = OpenRouterDecisions(client, "k")

        async def retrieve(self, *args, **_):  # noqa: ANN002
            return Retrieval([candidate("a").point], [], [])

    with TestClient(create_app()) as client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(client)
        client.app.state.search = Pipeline(
            httpx.AsyncClient(transport=httpx.MockTransport(handler))
        )
        response = client.post(
            "/v1/search",
            json={"query": QUERY, "pipeline": {"decider": "gemini_decisions"}},
            headers={"Accept": "text/event-stream"},
        )
    stages = [
        json.loads(f.split("data: ", 1)[1])
        for f in response.text.split("\n\n")
        if f.startswith("event: stage")
    ]
    decided = next(s for s in stages if s["stage"] == "gemini_decisions")
    assert decided["status"] == "ok" and decided["soft_budget_exceeded"] is True
    assert decided["retry_after_s"] == pytest.approx(0.05)
