"""F3: `/v1/answer` voice turn — short prompt, hard wall-clock budget, no fan-out.

Expected behavior comes from docs/api/voice-channel.md and the ADR 0001 latency
budget: a voice caller must get an `answer` frame within the turn budget, never
silence; group scope and citation grounding stay identical to the text channel.
"""

import asyncio
import json
import time

import httpx
import pytest
from openrouter_stream_mock import openrouter_sse
from test_decisions import candidate
from test_search_api import frames

from ragger.answer_llm import AnswerComplete, AnswerPayload, AnswerToken
from ragger.prompt_loader import PromptLoader, repo_prompts_dir
from ragger.router import RouterDecision
from ragger.search import Retrieval

pytest_plugins = ["test_search_auth"]


def with_hit(client):
    hit = candidate("alice").point

    class Pipeline:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([hit], [], [])

    client.app.state.search = Pipeline()
    return hit


def set_budget(client, monkeypatch, seconds):
    monkeypatch.setattr(
        client.app.state.ragger.settings, "answer_voice_budget_s", seconds
    )


class StallingGenerator:
    """Emits optional tokens, then hangs like a provider that stopped streaming."""

    def __init__(self, tokens=(), stall=30.0):
        self.tokens = tokens
        self.stall = stall
        self.closed = False
        self.prompts = []
        self.queries = []

    async def generate(self, query, fragments, **kwargs):
        await asyncio.sleep(self.stall)
        return AnswerPayload(text="Późno [1]", abstain=False)

    async def generate_stream(self, query, fragments, *, prompt_name="answer"):
        self.prompts.append(prompt_name)
        self.queries.append(query)
        try:
            for token in self.tokens:
                yield AnswerToken(token)
            await asyncio.sleep(self.stall)
            yield AnswerComplete(AnswerPayload(text="Późno [1]", abstain=False))
        finally:
            self.closed = True


def post(client, key, **body):
    return client.post(
        "/v1/answer",
        json={"query": "Ile kosztuje przelew?", **body},
        headers={"Authorization": f"Bearer {key.key}"},
    )


def test_voice_answer_uses_voice_prompt_and_keeps_grounded_sources(authenticated):
    client, _, key, _ = authenticated
    hit = with_hit(client)
    calls = []

    def handle(request):
        calls.append(json.loads(request.content))
        chunks = ['{"text":"Przelew kosztuje 5 zł', ' [1].","abstain":false}']
        return openrouter_sse(chunks)

    provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    from ragger.answer_llm import OpenRouterAnswer
    from ragger.config import Settings

    client.app.state.answer_generator = OpenRouterAnswer(
        provider, "synthetic-key", prompt_loader=PromptLoader(Settings(), provider)
    )
    response = post(client, key, style="voice", stream_tokens=True)
    asyncio.run(provider.aclose())

    assert response.status_code == 200
    events = frames(response.text)
    names = [name for name, _ in events]
    assert names[0] == "fragments" and names[-2:] == ["answer", "done"]
    assert "token" in names
    answer = events[-2][1]
    assert answer["text"] == "Przelew kosztuje 5 zł [1]."
    assert answer["abstain"] is False and answer["degraded"] == []
    assert answer["sources"][0]["chunk_id"] == str(hit.id)
    system = calls[0]["messages"][0]["content"]
    assert system == (repo_prompts_dir() / "answer_voice.md").read_text().strip()


@pytest.mark.parametrize("stream_tokens", [False, True])
def test_stalled_voice_generation_ends_within_budget_as_timeout(
    authenticated, monkeypatch, stream_tokens
):
    client, _, key, _ = authenticated
    with_hit(client)
    set_budget(client, monkeypatch, 0.3)
    generator = StallingGenerator(tokens=("Przelew",))
    client.app.state.answer_generator = generator

    started = time.perf_counter()
    response = post(client, key, style="voice", stream_tokens=stream_tokens)
    elapsed = time.perf_counter() - started

    assert response.status_code == 200
    assert elapsed < 3, "voice caller must not wait for a stalled provider"
    events = frames(response.text)
    names = [name for name, _ in events]
    assert names[-2:] == ["answer", "done"]
    assert ("token" in names) is stream_tokens
    answer = events[-2][1]
    assert answer["degraded"] == ["answer_timeout"]
    assert answer["abstain"] is True and answer["text"] == "Nie wiem."
    assert answer["sources"] == []
    assert generator.closed, "the provider stream must be cancelled, not leaked"
    assert generator.prompts == ["answer_voice"]


def test_slow_follow_up_rewrite_cannot_exceed_voice_budget(authenticated, monkeypatch):
    client, _, key, _ = authenticated
    with_hit(client)
    set_budget(client, monkeypatch, 0.6)

    class SlowRewriter:
        async def standalone(self, query, history):
            await asyncio.sleep(30)
            return "nigdy"

    class SearchSpy:
        queries = []

        async def retrieve(self, query, *args, **kwargs):
            self.queries.append(query)
            return Retrieval([candidate("alice").point], [], [])

    spy = SearchSpy()
    client.app.state.search = spy
    client.app.state.query_rewriter = SlowRewriter()
    client.app.state.answer_generator = StallingGenerator(stall=0)
    started = time.perf_counter()
    response = post(
        client,
        key,
        style="voice",
        history=[{"role": "user", "content": "A przelew?"}],
    )
    assert time.perf_counter() - started < 3
    assert response.status_code == 200
    answer = frames(response.text)[-2][1]
    # A late rewrite falls back to the caller's own question, not a degraded turn.
    assert spy.queries and "nigdy" not in spy.queries
    assert answer["degraded"] == [] and answer["text"] == "Późno [1]"


@pytest.mark.parametrize("stream_tokens", [False, True])
def test_text_style_is_not_bounded_by_voice_budget(
    authenticated, monkeypatch, stream_tokens
):
    client, _, key, _ = authenticated
    with_hit(client)
    set_budget(client, monkeypatch, 0.05)
    client.app.state.answer_generator = StallingGenerator(stall=0.3)

    answer = frames(post(client, key, stream_tokens=stream_tokens).text)[-2][1]

    assert answer["text"] == "Późno [1]" and answer["degraded"] == []


def test_voice_skips_decomposition_fan_out(authenticated):
    client, _, key, _ = authenticated
    with_hit(client)

    class DecomposeRouter:
        async def classify(self, query):
            return RouterDecision(label="decompose", source="model")

    class ForbiddenDecomposer:
        async def decompose(self, query):
            raise AssertionError("voice turn must not fan out")

    client.app.state.query_router = DecomposeRouter()
    client.app.state.question_decomposer = ForbiddenDecomposer()
    client.app.state.answer_generator = StallingGenerator(stall=0)

    answer = frames(post(client, key, style="voice").text)[-2][1]

    assert "sections" not in answer
    assert answer["text"] == "Późno [1]"


def test_voice_key_cannot_reach_a_foreign_group(authenticated):
    client, _, key, _ = authenticated
    with_hit(client)
    generator = StallingGenerator(stall=0)
    client.app.state.answer_generator = generator

    response = post(client, key, style="voice", scope={"group_ids": ["foreign"]})

    assert response.status_code == 403
    assert response.json()["error"] == "forbidden_group"
    assert generator.prompts == []


def test_unknown_style_is_rejected(authenticated):
    client, _, key, _ = authenticated
    assert post(client, key, style="sing").status_code == 422


def test_stalled_prompt_fetch_is_cached_for_the_next_voice_turn(
    authenticated, monkeypatch
):
    """A slow Langfuse must not keep every voice turn timing out (review F3-REV-01)."""
    client, _, key, _ = authenticated
    with_hit(client)
    set_budget(client, monkeypatch, 0.3)
    from ragger.answer_llm import OpenRouterAnswer
    from ragger.config import Settings

    def handle(request):
        return openrouter_sse(['{"text":"Szybko [1]","abstain":false}'])

    provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    loader = PromptLoader(Settings(), provider)
    fetches = []

    async def slow_langfuse(name, label):
        fetches.append(name)
        await asyncio.sleep(0.6)
        return None  # remote unavailable -> repo prompt is cached

    monkeypatch.setattr(loader, "_fetch_langfuse", slow_langfuse)
    client.app.state.answer_generator = OpenRouterAnswer(
        provider, "synthetic-key", prompt_loader=loader
    )

    first = frames(post(client, key, style="voice").text)[-2][1]
    time.sleep(0.8)  # the shielded fetch finishes in the background
    second = frames(post(client, key, style="voice").text)[-2][1]
    asyncio.run(provider.aclose())

    assert first["degraded"] == ["answer_timeout"]
    assert second["degraded"] == [] and second["text"] == "Szybko [1]"
    assert fetches == ["answer_voice"]
