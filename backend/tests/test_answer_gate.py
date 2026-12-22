"""RT-02: the gate in /v1/answer — clarify/refuse skip retrieval and the LLM."""

import json
import logging

import pytest
from test_search_api import frames
from test_search_auth import authenticated  # noqa: F401  (fixture)

from ragger.answer_api import GATE_MESSAGES
from ragger.router import RouterDecision


def auth(key):
    return {"Authorization": f"Bearer {key.key}"}


class FixedRouter:
    def __init__(self, label):
        self.label = label
        self.calls = []

    async def classify(self, query):
        self.calls.append(query)
        return RouterDecision(label=self.label, source="model")


class ForbiddenPipeline:
    async def retrieve(self, *args, **kwargs):
        raise AssertionError("retrieval must not run for a gated question")


class ForbiddenGenerator:
    async def generate(self, *args):
        raise AssertionError("the answer LLM must not run for a gated question")

    async def generate_stream(self, *args):
        raise AssertionError("the answer LLM must not run for a gated question")


def ask(client, key, **body):
    return client.post(
        "/v1/answer", headers=auth(key), json={"query": "Co u Was słychać?", **body}
    )


@pytest.mark.parametrize("label", ["clarify", "refuse"])
def test_gated_question_gets_a_friendly_message_without_retrieval_or_llm(
    authenticated,  # noqa: F811
    label,
):
    client, _, key, _ = authenticated
    client.app.state.query_router = FixedRouter(label)
    client.app.state.search = ForbiddenPipeline()
    client.app.state.answer_generator = ForbiddenGenerator()
    response = ask(client, key)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = frames(response.text)
    assert [n for n, _ in events] == ["fragments", "answer", "done"]
    fragments, answer, done = (data for _, data in events)
    assert fragments["query_class"] == label
    assert fragments["message"] == GATE_MESSAGES[label]
    assert fragments["results"] == [] and fragments["abstain"] is True
    assert answer["text"] == GATE_MESSAGES[label] and answer["abstain"] is True
    assert answer["sources"] == [] and answer["degraded"] == []
    assert done["trace_id"] == fragments["trace_id"] == response.headers["x-trace-id"]


@pytest.mark.parametrize("label", ["retrieve", "decompose"])
def test_retrieve_and_decompose_run_the_normal_pipeline(authenticated, label):  # noqa: F811
    client, _, key, _ = authenticated
    client.app.state.query_router = FixedRouter(label)
    response = ask(client, key, query="Ile kosztuje przelew?")
    events = frames(response.text)
    assert [n for n, _ in events] == ["fragments", "answer", "done"]
    assert events[0][1]["query_class"] == "retrieve"
    assert "message" not in events[0][1] or events[0][1]["message"] is None


def test_without_a_router_obvious_chitchat_is_still_refused(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    client.app.state.query_router = None
    client.app.state.search = ForbiddenPipeline()
    response = ask(client, key, query="Cześć!")
    events = frames(response.text)
    assert events[0][1]["query_class"] == "refuse"


def test_follow_up_with_history_never_consults_the_paid_classifier(
    authenticated,  # noqa: F811
):
    client, _, key, _ = authenticated
    router = FixedRouter("refuse")  # would wrongly refuse a short follow-up
    client.app.state.query_router = router
    response = ask(
        client,
        key,
        query="a w banku B?",
        history=[{"role": "user", "content": "Ile kosztuje przelew w banku A?"}],
    )
    assert router.calls == []
    assert frames(response.text)[0][1]["query_class"] == "retrieve"


def test_gated_turn_is_stored_in_the_conversation(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    client.app.state.query_router = FixedRouter("refuse")
    conversation_id = client.post("/v1/conversations", headers=auth(key)).json()[
        "conversation_id"
    ]
    ask(client, key, query="Opowiedz dowcip", conversation_id=conversation_id)
    detail = client.get(f"/v1/conversations/{conversation_id}", headers=auth(key))
    turn = detail.json()["items"][0]
    assert turn["question"] == "Opowiedz dowcip"
    assert turn["answer"] == GATE_MESSAGES["refuse"] and turn["abstain"] is True


@pytest.mark.parametrize("label", ["clarify", "refuse"])
def test_gated_question_still_gets_403_for_a_foreign_group(
    authenticated,  # noqa: F811
    label,
    caplog,
):
    client, _, key, _ = authenticated
    client.app.state.query_router = FixedRouter(label)
    client.app.state.search = ForbiddenPipeline()
    client.app.state.answer_generator = ForbiddenGenerator()
    with caplog.at_level(logging.WARNING):
        response = ask(client, key, scope={"group_ids": ["foreign"]})
    assert response.status_code == 403
    assert response.json()["error"] == "forbidden_group"
    assert response.json()["trace_id"] == response.headers["x-trace-id"]
    record = next(r for r in caplog.records if r.name == "ragger.security")
    assert json.loads(record.getMessage())["requested_group_id"] == "foreign"
    assert key.key not in caplog.text + response.text


def test_gated_question_with_own_group_is_answered_by_the_gate(
    authenticated,  # noqa: F811
):
    client, _, key, gid = authenticated
    client.app.state.query_router = FixedRouter("refuse")
    response = ask(client, key, scope={"group_ids": [gid]})
    assert response.status_code == 200
    assert frames(response.text)[0][1]["query_class"] == "refuse"


def test_gated_question_with_invalid_scope_is_400(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    client.app.state.query_router = FixedRouter("clarify")
    response = ask(client, key, scope={"doc_ids": ["not-a-uuid"]})
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_scope"


def test_forbidden_group_does_not_store_a_gated_turn(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    client.app.state.query_router = FixedRouter("refuse")
    conversation_id = client.post("/v1/conversations", headers=auth(key)).json()[
        "conversation_id"
    ]
    response = ask(
        client,
        key,
        query="Opowiedz dowcip",
        conversation_id=conversation_id,
        scope={"group_ids": ["foreign"]},
    )
    assert response.status_code == 403
    detail = client.get(f"/v1/conversations/{conversation_id}", headers=auth(key))
    assert detail.json()["items"] == []


def test_search_endpoint_is_not_gated(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    router = FixedRouter("refuse")
    client.app.state.query_router = router
    response = client.post("/v1/search", headers=auth(key), json={"query": "Cześć!"})
    assert response.status_code == 200
    assert response.json()["query_class"] == "retrieve"
    assert router.calls == []
    json.dumps(response.json())
