"""D-151: time to first token is reported, and never summed with the stages."""

from __future__ import annotations

import asyncio
import json

import httpx
from test_ag01_query_normalize import _Loader, _post
from test_answer_llm import fragments, llm_answer

from ragger.query_rewrite import FIRST_TOKEN_MS, OpenRouterQueryRewriter
from ragger.search_api import SEQUENTIAL_TIMING_KEYS

DELAY_S = 0.05


class _Sse(httpx.AsyncByteStream):
    """A role-only packet at once, then the content after `delay`."""

    def __init__(self, content: str, delay: float = DELAY_S) -> None:
        self.content, self.delay = content, delay

    async def __aiter__(self):
        yield self._data({"choices": [{"delta": {"role": "assistant"}}]})
        await asyncio.sleep(self.delay)
        for piece in (self.content[:5], self.content[5:]):
            yield self._data({"choices": [{"delta": {"content": piece}}]})
        yield self._data({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        yield b"data: [DONE]\n\n"

    @staticmethod
    def _data(packet: dict[str, object]) -> bytes:
        return f"data: {json.dumps(packet)}\n\n".encode()


def _client(content: str, delay: float = DELAY_S) -> httpx.AsyncClient:
    def handle(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=_Sse(content, delay),
        )

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def test_streamed_rewrite_keeps_its_text_and_measures_the_first_content_token():
    async def run():
        async with _client('{"standalone_query": "opłata za kartę"}') as http:
            rewriter = OpenRouterQueryRewriter(http, "k", prompt_loader=_Loader())
            assert await rewriter.normalize("ile za kartę") == "opłata za kartę"
        # The role-only packet is not a token.
        assert FIRST_TOKEN_MS.get() >= DELAY_S * 1000 * 0.9

    asyncio.run(run())


def test_slow_stream_still_ends_at_the_rewrite_time_limit(monkeypatch):
    monkeypatch.setattr("ragger.query_rewrite.NORMALIZE_TIMEOUT_S", 0.02)

    async def run():
        async with _client('{"standalone_query": "x"}', delay=5) as http:
            rewriter = OpenRouterQueryRewriter(http, "k", prompt_loader=_Loader())
            assert await asyncio.wait_for(rewriter.normalize("q"), 1) is None
        assert FIRST_TOKEN_MS.get() is None

    asyncio.run(run())


def test_search_reports_rewrite_ttft_outside_the_stage_sum(tmp_path, monkeypatch):
    class Rewriter:
        async def normalize(self, query):  # noqa: ANN001
            FIRST_TOKEN_MS.set(12.5)
            return "inne pytanie"

    body, _ = _post(tmp_path, monkeypatch, Rewriter(), query="wypłata poza EOG")
    timings = body["timings_ms"]
    assert timings["rewrite_ttft"] == 12.5
    summed = sum(timings[k] for k in (*SEQUENTIAL_TIMING_KEYS, "other") if k in timings)
    assert abs(summed - timings["total"]) < 0.001


def test_search_omits_rewrite_ttft_when_the_model_did_not_stream(tmp_path, monkeypatch):
    class Rewriter:
        async def normalize(self, query):  # noqa: ANN001
            return "inne pytanie"

    body, _ = _post(tmp_path, monkeypatch, Rewriter(), query="wypłata poza EOG")
    assert "rewrite" in body["timings_ms"]
    assert "rewrite_ttft" not in body["timings_ms"]


def test_answer_without_client_streaming_reports_generation_ttft():
    async def run():
        content = json.dumps({"text": "Odpowiedź [1]", "abstain": False})
        async with _client(content) as http:
            result = await llm_answer(http, "synthetic-key").generate("q", fragments())
        assert result.text == "Odpowiedź [1]"
        ttft = result.timings_ms["generation_ttft"]
        assert DELAY_S * 1000 * 0.9 <= ttft <= result.timings_ms["ttlt_ms"]

    asyncio.run(run())
