"""QA-01: every executed answer route belongs to the original question."""

import json

import httpx
import pytest
from otlp import events as otlp_events
from pydantic import SecretStr
from test_answer_decomposition import PARTS, QUERY, setup
from test_answer_gate import ask
from test_search_api import frames
from test_search_auth import authenticated  # noqa: F401

from ragger.contracts.search import DEFAULT_GEMINI_DECISION_MODEL as MODEL
from ragger.langfuse_trace import LangfuseTracer
from ragger.router import DecisionsRouter


@pytest.fixture
def traced_answer(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    events = []

    def collect(request):
        events.extend(otlp_events(request.content))
        return httpx.Response(200, json={})

    client.app.state.langfuse = LangfuseTracer(
        httpx.AsyncClient(transport=httpx.MockTransport(collect)),
        base_url="https://langfuse.test",
        public_key="public",
        secret_key=SecretStr("synthetic-secret"),
    )
    return client, key, events


def test_gated_answer_exports_router_usage_under_original_question(traced_answer):
    client, key, events = traced_answer

    def classify(request):
        return httpx.Response(
            200,
            json={
                "answers": {
                    "route": {
                        "type": "choice",
                        "choice": "clarify",
                        "probabilities": {"retrieve": 0.1, "clarify": 0.9},
                    }
                },
                "usage": {"prompt_tokens": 13, "completion_tokens": 2, "cost": 0.001},
                "model": MODEL,
            },
        )

    client.app.state.query_router = DecisionsRouter(
        httpx.AsyncClient(transport=httpx.MockTransport(classify)), "synthetic-router"
    )
    response = ask(client, key)
    trace_id = response.headers["x-trace-id"]
    assert frames(response.text)[0][1]["query_class"] == "clarify"
    roots = [e["body"] for e in events if e["type"] == "trace-create"]
    assert [(r["id"], r["name"]) for r in roots] == [(trace_id, "v1/answer")]
    (generation,) = [e["body"] for e in events if e["type"] == "generation-create"]
    (routing,) = [e["body"] for e in events if e["body"]["name"] == "router"]
    assert routing["metadata"]["candidate_count"] == 2
    assert routing["metadata"]["top_id"] == "clarify"
    assert routing["metadata"]["top_score"] == 0.9
    assert generation["traceId"] == trace_id
    assert generation["model"] == MODEL
    assert generation["usageDetails"]["input"] == 13
    assert generation["costDetails"]["total"] == 0.001
    assert "synthetic-router" not in json.dumps(events)
    assert roots[0]["input"]["query"] == "Co u Was słychać?"
    assert roots[0]["output"]
    assert routing["input"] == "Co u Was słychać?"
    assert generation["output"]["route"]["choice"] == "clarify"


def test_fanout_exports_one_root_and_correlates_every_section(traced_answer):
    client, key, events = traced_answer
    setup(client, PARTS[:2])
    response = ask(client, key, query=QUERY, stream_tokens=True)
    trace_id = response.headers["x-trace-id"]
    fragments = frames(response.text)[0][1]
    assert [s["trace_id"] for s in fragments["sections"]] == [trace_id, trace_id]
    roots = [e["body"] for e in events if e["type"] == "trace-create"]
    assert [r["id"] for r in roots] == [trace_id]
    assert roots[0]["input"]["query"] == QUERY
    assert [s["query"] for s in roots[0]["output"]["sections"]] == PARTS[:2]
    observations = [e["body"] for e in events if e["type"] != "trace-create"]
    assert sum(o["name"] == "router" for o in observations) == 3
    assert {o["traceId"] for o in observations} == {trace_id}


def test_forbidden_scope_keeps_question_trace_without_retrieval(traced_answer):
    client, key, events = traced_answer
    response = client.post(
        "/v1/search",
        headers={"Authorization": f"Bearer {key.key}"},
        json={"query": "pytanie", "scope": {"group_ids": ["foreign"]}},
    )
    assert response.status_code == 403
    (root,) = events
    assert root["type"] == "trace-create"
    assert root["body"]["id"] == response.headers["x-trace-id"]
    assert root["body"]["input"]["query"] == "pytanie"
    assert "output" not in root["body"]


def test_rules_report_selected_class_without_inventing_score(traced_answer):
    client, key, events = traced_answer
    client.app.state.query_router = None
    response = ask(client, key)
    assert response.status_code == 200
    (route,) = [e["body"] for e in events if e["body"]["name"] == "router"]
    assert route["metadata"]["top_id"] == route["metadata"]["query_class"]
    assert route["metadata"]["candidate_count"] == 1
    assert route["metadata"].get("top_score") is None
