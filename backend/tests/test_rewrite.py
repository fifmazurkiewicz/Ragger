"""API-09: follow-up question rewritten into a standalone one (safe fallback)."""

import asyncio
import json

import httpx
import pytest
from test_answer_api import frames

from ragger.config import Settings
from ragger.contracts.search import HistoryTurn
from ragger.prompt_loader import PromptLoader
from ragger.rewrite import QuestionRewriter

pytest_plugins = ["test_search_auth"]

HISTORY = [
    HistoryTurn(role="user", content="Ile kosztuje przelew w banku A?"),
    HistoryTurn(role="assistant", content="5 zł [1]."),
]


def completion(content: str, finish: str = "stop") -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"finish_reason": finish, "message": {"content": content}}]},
    )


def rewriter(handler, key="synthetic-key") -> QuestionRewriter:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return QuestionRewriter(client, key, prompt_loader=PromptLoader(Settings(), client))


def run(coro):
    return asyncio.run(coro)


def test_no_history_or_no_key_never_calls_provider():
    def handle(request):
        pytest.fail("provider must not be called")

    assert run(rewriter(handle).rewrite("a w banku B?", [])) == "a w banku B?"
    assert run(rewriter(handle, key="").rewrite("a w banku B?", HISTORY)) == (
        "a w banku B?"
    )


def test_follow_up_is_rewritten_with_history_as_untrusted_data():
    seen = []

    def handle(request):
        seen.append(json.loads(request.content))
        return completion(json.dumps({"query": "Ile kosztuje przelew w banku B?"}))

    result = run(rewriter(handle).rewrite("a w banku B?", HISTORY))
    assert result == "Ile kosztuje przelew w banku B?"
    messages = seen[0]["messages"]
    assert [m["role"] for m in messages] == ["system", "user"]
    context = json.loads(messages[1]["content"])
    assert set(context) == {"_type", "history_untrusted", "user_question_untrusted"}
    assert context["user_question_untrusted"] == "a w banku B?"
    assert context["history_untrusted"][0] == {
        "role": "user",
        "content": "Ile kosztuje przelew w banku A?",
    }


@pytest.mark.parametrize(
    "outcome",
    [
        completion("not json"),
        completion('{"query": ""}'),
        completion('{"query": "   "}'),
        completion('{"query": "x", "extra": 1}'),
        completion('{"query": "x"}', finish="length"),
        completion('{"query": "' + "a" * 2001 + '"}'),
        httpx.Response(503, text="synthetic-provider-secret"),
        httpx.Response(200, json={"choices": []}),
    ],
)
def test_invalid_or_failed_rewrite_falls_back_to_original(outcome, caplog):
    result = run(rewriter(lambda r: outcome).rewrite("a w banku B?", HISTORY))
    assert result == "a w banku B?"
    assert "synthetic-provider-secret" not in caplog.text
    assert "banku" not in caplog.text


def test_transport_error_falls_back_to_original():
    def handle(request):
        raise httpx.ReadTimeout("synthetic-timeout")

    assert run(rewriter(handle).rewrite("a w banku B?", HISTORY)) == "a w banku B?"


def test_answer_endpoint_retrieves_with_the_rewritten_question(authenticated):
    client, _, key, _ = authenticated
    asked = []

    class Pipeline:
        async def retrieve(self, query, *args):
            asked.append(query)
            from ragger.search import Retrieval

            return Retrieval([], [], [])

    class FakeRewriter:
        async def rewrite(self, query, history):
            assert [t.role for t in history] == ["user", "assistant"]
            return "Ile kosztuje przelew w banku B?"

    client.app.state.search = Pipeline()
    client.app.state.question_rewriter = FakeRewriter()
    response = client.post(
        "/v1/answer",
        json={
            "query": "a w banku B?",
            "history": [t.model_dump() for t in HISTORY],
        },
        headers={"Authorization": f"Bearer {key.key}"},
    )
    assert response.status_code == 200
    assert asked == ["Ile kosztuje przelew w banku B?"]
    assert [name for name, _ in frames(response.text)] == [
        "fragments",
        "answer",
        "done",
    ]


def test_answer_without_history_does_not_touch_the_rewriter(authenticated):
    client, _, key, _ = authenticated

    class Pipeline:
        async def retrieve(self, query, *args):
            assert query == "q"
            from ragger.search import Retrieval

            return Retrieval([], [], [])

    class ExplodingRewriter:
        async def rewrite(self, query, history):
            raise AssertionError("must not be called without history")

    client.app.state.search = Pipeline()
    client.app.state.question_rewriter = ExplodingRewriter()
    response = client.post(
        "/v1/answer",
        json={"query": "q"},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    assert response.status_code == 200
