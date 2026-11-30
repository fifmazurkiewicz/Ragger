import pytest
from test_search_api import frames

pytest_plugins = ["test_search_auth"]


@pytest.mark.parametrize("has_fragment", [False, True])
def test_answer_streams_fragments_then_explicit_stub_abstention(
    authenticated, has_fragment
):
    client, _, key, _ = authenticated
    if has_fragment:
        from test_drex import candidate

        from ragger.search import Retrieval

        hit = candidate("alice").point

        class Pipeline:
            async def retrieve(self, *args):
                return Retrieval([hit], [], [])

        client.app.state.search = Pipeline()
    response = client.post(
        "/v1/answer",
        json={"query": "q"},
        headers={"Authorization": f"Bearer {key.key}", "Accept": "text/event-stream"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = frames(response.text)
    assert [name for name, _ in events] == ["fragments", "answer", "done"]
    assert len(events[0][1]["results"]) == int(has_fragment)
    if has_fragment:
        assert events[0][1]["results"][0]["chunk_id"] == str(hit.id)
        assert events[0][1]["results"][0]["text"] == hit.payload["text"]
    assert events[1][1] == {
        "text": "Nie wiem.",
        "abstain": True,
        "stub": False,
        "sources": [],
        "degraded": ["answer_unavailable"] if has_fragment else [],
    }
    assert events[2][1]["trace_id"] == response.headers["x-trace-id"]


@pytest.mark.parametrize(
    "body,status",
    [
        ({"query": "q", "scope": {"group_ids": ["foreign"]}}, 403),
        ({"query": ""}, 400),
        ({"query": "q", "owner_id": "secret-synthetic"}, 400),
    ],
)
def test_answer_reuses_safe_scope_and_validation(authenticated, body, status):
    client, _, key, _ = authenticated
    response = client.post(
        "/v1/answer", json=body, headers={"Authorization": f"Bearer {key.key}"}
    )
    assert response.status_code == status
    assert "secret-synthetic" not in response.text


def test_answer_requires_bearer(authenticated):
    client, _, _, _ = authenticated
    assert client.post("/v1/answer", json={"query": "q"}).status_code == 401


def test_answer_retrieval_failure_is_safe(authenticated):
    client, _, key, _ = authenticated
    client.app.state.search = None
    response = client.post(
        "/v1/answer",
        json={"query": "q"},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    assert response.status_code == 503
    assert response.json()["error"] == "index_unavailable"


def test_answer_is_registered_as_sse_in_openapi(authenticated):
    client, _, _, _ = authenticated
    operation = client.app.openapi()["paths"]["/v1/answer"]["post"]
    assert set(operation["responses"]["200"]["content"]) == {"text/event-stream"}
    assert operation["security"] == [{"ApiKeyBearer": []}]


@pytest.mark.parametrize("empty", [False, True])
def test_answer_gemini_sse_and_scope_denial_never_calls_llm(authenticated, empty):
    import asyncio
    import json

    import httpx
    from test_drex import candidate

    from ragger.answer_llm import OpenRouterAnswer
    from ragger.search import Retrieval

    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        async def retrieve(self, *args):
            return Retrieval([] if empty else [hit], [], [])

    calls = []

    def handle(request):
        calls.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": '{"text":"Treść [1]","abstain":false}'},
                    }
                ]
            },
        )

    provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    client.app.state.search = Pipeline()
    from ragger.config import Settings
    from ragger.prompt_loader import PromptLoader

    client.app.state.answer_generator = OpenRouterAnswer(
        provider,
        "synthetic-key",
        prompt_loader=PromptLoader(Settings(), provider),
    )
    headers = {"Authorization": f"Bearer {key.key}"}
    denied = client.post(
        "/v1/answer",
        json={"query": "q", "scope": {"group_ids": ["foreign"]}},
        headers=headers,
    )
    assert denied.status_code == 403 and calls == []
    response = client.post("/v1/answer", json={"query": "q"}, headers=headers)
    asyncio.run(provider.aclose())
    events = frames(response.text)
    assert [e[0] for e in events] == ["fragments", "answer", "done"]
    result = events[1][1]
    assert result["stub"] is False
    assert result["abstain"] is empty
    assert len(calls) == (0 if empty else 1)
    assert result["text"] == ("Nie wiem." if empty else "Treść [1]")
    assert result["sources"] == (
        []
        if empty
        else [
            {
                "citation": 1,
                "chunk_id": str(hit.id),
                "doc_id": hit.payload["doc_id"],
                "title": hit.payload["title"],
                "page": hit.payload["page"],
            }
        ]
    )
