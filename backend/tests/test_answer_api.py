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
            async def retrieve(self, *args, **kwargs):
                return Retrieval([hit], [], [])

        client.app.state.search = Pipeline()
    response = client.post(
        "/v1/answer",
        json={"query": "q", "stream_tokens": False},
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
    answer = events[1][1]
    assert answer["text"] == "Nie wiem."
    assert answer["abstain"] is True
    assert answer["stub"] is False
    assert answer["sources"] == []
    assert answer["degraded"] == (["answer_unavailable"] if has_fragment else [])
    assert "total_ms" in answer["timings_ms"]
    assert answer["timings_ms"]["total_ms"] >= 0
    assert events[2][1]["trace_id"] == response.headers["x-trace-id"]


@pytest.mark.parametrize(
    "body,status",
    [
        ({"query": "q", "scope": {"group_ids": ["foreign"]}}, 403),
        ({"query": ""}, 422),
        ({"query": "q", "owner_id": "secret-synthetic"}, 422),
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
        async def retrieve(self, *args, **kwargs):
            return Retrieval([] if empty else [hit], [], [])

    calls = []

    def handle(request):
        body = json.loads(request.content)
        calls.append(body)
        assert body.get("stream") is True
        from openrouter_stream_mock import openrouter_sse

        return openrouter_sse(['{"text":"Tre', 'ść [1]","abstain":false}'])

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
    names = [e[0] for e in events]
    assert names == ["fragments", "answer", "done"]
    assert "token" not in names
    result = events[-2][1]
    assert result["stub"] is False
    assert result["abstain"] is empty
    assert len(calls) == (0 if empty else 1)
    assert result["text"] == ("Nie wiem." if empty else "Na podstawie Test, treść [1]")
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
                "page_end": hit.payload["page_end"],
                "section": hit.payload["section"],
                "content_hash": hit.payload["content_hash"],
                "source_url": None,
            }
        ]
    )
    timings = result["timings_ms"]
    assert timings["total_ms"] >= 0
    if empty:
        assert "ttft_ms" not in timings and "ttlt_ms" not in timings
    # Search JSON timings are reused when Drex ran (may be absent if pipeline stub).
    if "gemini_decisions" in events[0][1].get("timings_ms", {}):
        assert (
            timings["gemini_decisions"]
            == events[0][1]["timings_ms"]["gemini_decisions"]
        )
    assert "drex" not in timings


def test_answer_with_evidence_accepts_length_finish_json(authenticated):
    """Retrieval hits must become a grounded answer even if Gemini hits length."""
    import asyncio
    import json

    import httpx
    from test_drex import candidate

    from ragger.answer_llm import OpenRouterAnswer
    from ragger.config import Settings
    from ragger.prompt_loader import PromptLoader
    from ragger.search import Retrieval

    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([hit], [], [])

    def handle(request):
        body = json.loads(request.content)
        assert body["max_tokens"] == 4000
        assert body["reasoning"] == {"effort": "low"}
        assert body.get("stream") is True
        from openrouter_stream_mock import openrouter_sse

        payload = json.dumps({"text": "Treść z dokumentu [1]", "abstain": False})
        return openrouter_sse([payload], finish_reason="length")

    provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    client.app.state.search = Pipeline()
    client.app.state.answer_generator = OpenRouterAnswer(
        provider,
        "synthetic-key",
        prompt_loader=PromptLoader(Settings(), provider),
    )
    client.app.state.ragger.settings = client.app.state.ragger.settings.model_copy(
        update={"answer_min_rerank_score": None}
    )
    response = client.post(
        "/v1/answer",
        json={"query": "ile kosztuje?"},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    asyncio.run(provider.aclose())
    events = frames(response.text)
    assert len(events[0][1]["results"]) == 1
    answer = events[-2][1]
    assert answer["abstain"] is False
    assert answer["text"] == "Na podstawie Test, treść z dokumentu [1]"
    assert answer["sources"][0]["chunk_id"] == str(hit.id)


def test_answer_stream_exposes_generation_timings(authenticated):
    import asyncio
    import json

    import httpx
    from test_drex import candidate

    from ragger.answer_llm import OpenRouterAnswer
    from ragger.config import Settings
    from ragger.prompt_loader import PromptLoader
    from ragger.search import Retrieval

    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([hit], [], [])

    def handle(request):
        body = json.loads(request.content)
        assert body.get("stream") is True
        from openrouter_stream_mock import openrouter_sse

        payload = json.dumps({"text": "Treść [1]", "abstain": False})
        return openrouter_sse([payload])

    provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    client.app.state.search = Pipeline()
    client.app.state.answer_generator = OpenRouterAnswer(
        provider,
        "synthetic-key",
        prompt_loader=PromptLoader(Settings(), provider),
    )
    response = client.post(
        "/v1/answer",
        json={"query": "q", "stream_tokens": True},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    asyncio.run(provider.aclose())
    assert response.status_code == 200
    events = frames(response.text)
    assert [name for name, _ in events] == [
        "fragments",
        "token",
        "answer",
        "done",
    ]
    timings = events[-2][1]["timings_ms"]
    assert set(timings) >= {"ttft_ms", "ttlt_ms", "total_ms"}
    assert timings["ttft_ms"] >= 0
    assert timings["ttlt_ms"] >= timings["ttft_ms"]
    assert timings["total_ms"] >= timings["ttlt_ms"]


def test_answer_stream_emits_tokens_before_answer(authenticated):
    import asyncio
    import json

    import httpx
    from openrouter_stream_mock import openrouter_sse
    from test_drex import candidate

    from ragger.answer_llm import OpenRouterAnswer
    from ragger.config import Settings
    from ragger.prompt_loader import PromptLoader
    from ragger.search import Retrieval

    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([hit], [], [])

    def handle(request):
        assert json.loads(request.content).get("stream") is True
        return openrouter_sse(['{"text":"Al', 'fa [1]",', '"abstain":false}'])

    provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    client.app.state.search = Pipeline()
    client.app.state.answer_generator = OpenRouterAnswer(
        provider,
        "synthetic-key",
        prompt_loader=PromptLoader(Settings(), provider),
    )
    response = client.post(
        "/v1/answer",
        json={"query": "q", "stream_tokens": True},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    asyncio.run(provider.aclose())
    events = frames(response.text)
    names = [name for name, _ in events]
    assert names.index("fragments") < names.index("token") < names.index("answer")
    assert names.count("token") >= 2
    assert events[-2][1]["text"] == "Na podstawie Test, alfa [1]"


def test_answer_stream_tokens_false_skips_token_events(authenticated):
    import asyncio
    import json

    import httpx
    from openrouter_stream_mock import openrouter_sse
    from test_drex import candidate

    from ragger.answer_llm import OpenRouterAnswer
    from ragger.config import Settings
    from ragger.prompt_loader import PromptLoader
    from ragger.search import Retrieval

    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([hit], [], [])

    def handle(request):
        assert json.loads(request.content).get("stream") is True
        return openrouter_sse(['{"text":"Bez tokenów [1]","abstain":false}'])

    provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    client.app.state.search = Pipeline()
    client.app.state.answer_generator = OpenRouterAnswer(
        provider,
        "synthetic-key",
        prompt_loader=PromptLoader(Settings(), provider),
    )
    response = client.post(
        "/v1/answer",
        json={"query": "q", "stream_tokens": False},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    asyncio.run(provider.aclose())
    events = frames(response.text)
    assert [name for name, _ in events] == ["fragments", "answer", "done"]
    assert events[-2][1]["text"] == "Na podstawie Test, bez tokenów [1]"


@pytest.mark.parametrize("stream_tokens", [True, False])
def test_answer_openapi_accepts_stream_tokens(authenticated, stream_tokens):
    client, _, key, _ = authenticated
    response = client.post(
        "/v1/answer",
        json={"query": "q", "stream_tokens": stream_tokens},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    assert response.status_code == 200
