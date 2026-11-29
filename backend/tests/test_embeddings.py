import asyncio
import json
import socket

import httpx
import pytest

from ragger.contracts.index import IndexingError
from ragger.embeddings import OpenRouterEmbeddings


def response(texts):
    return {
        "data": [
            {"index": i, "embedding": [float(i + 1)] * 1024}
            for i in reversed(range(len(texts)))
        ],
        "usage": {"prompt_tokens": 10, "total_tokens": 10},
    }


def test_batch_preserves_order_and_query_cache_is_bounded_and_immutable():
    calls = []

    def handle(request):
        body = json.loads(request.content)
        assert body["model"] == "baai/bge-m3"
        assert request.extensions["timeout"]["read"] == 7
        calls.append(body["input"])
        return httpx.Response(200, json=response(body["input"]))

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            embed = OpenRouterEmbeddings(
                client, "fake", batch_size=2, cache_size=1, timeout=7
            )
            assert await embed.embed_documents(["a", "b", "c"]) == [
                [1.0] * 1024,
                [2.0] * 1024,
                [1.0] * 1024,
            ]
            vector = await embed.embed_query("a")
            vector[0] = 99
            assert (await embed.embed_query("a"))[0] == 1
            await embed.embed_query("b")
            await embed.embed_query("a")
            assert await embed.embed_documents([]) == []
        assert calls == [["a", "b"], ["c"], ["a"], ["b"], ["a"]]

    asyncio.run(run())


@pytest.mark.parametrize(
    "fault",
    [
        "timeout",
        "401",
        "429",
        "503",
        "json",
        "dimension",
        "nan",
        "zero",
        "duplicate",
        "missing",
    ],
)
def test_provider_failures_are_safe_and_not_cached(fault):
    calls = []

    def handle(request):
        calls.append(1)
        if fault == "timeout":
            raise httpx.ReadTimeout("secret user text", request=request)
        if fault.isdigit():
            return httpx.Response(int(fault), text="secret user text")
        if fault == "json":
            return httpx.Response(200, text="secret user text")
        data = response(["a"])
        if fault == "dimension":
            data["data"][0]["embedding"] = [1.0]
        elif fault == "nan":
            return httpx.Response(200, text='{"data":[{"index":0,"embedding":[NaN]}]}')
        elif fault == "zero":
            data["data"][0]["embedding"] = [0.0] * 1024
        elif fault == "duplicate":
            data["data"] *= 2
        else:
            data["data"] = []
        return httpx.Response(200, json=data)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            embed = OpenRouterEmbeddings(client, "secret")
            for _ in range(2):
                with pytest.raises(IndexingError) as exc:
                    await embed.embed_query("private question")
                assert str(exc.value) == "embedding_unavailable"
                assert exc.value.__cause__ is None
        assert len(calls) == 2

    asyncio.run(run())


def test_real_network_is_blocked_even_with_a_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic")
    with socket.socket() as sock:
        with pytest.raises(AssertionError, match="blocked"):
            sock.connect(("127.0.0.1", 443))


@pytest.mark.integration
def test_integration_marker_does_not_allow_openrouter():
    with pytest.raises(AssertionError, match="blocked"):
        socket.getaddrinfo("openrouter.ai", 443)
    with socket.socket() as sock:
        with pytest.raises(AssertionError, match="blocked"):
            sock.connect(("192.0.2.1", 443))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        with pytest.raises(AssertionError, match="blocked"):
            sock.sendto(b"synthetic", ("192.0.2.1", 443))


def test_missing_key_never_calls_transport():
    def handle(request):
        pytest.fail("missing key made a request")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            with pytest.raises(IndexingError):
                await OpenRouterEmbeddings(client, "").embed_query("a")

    asyncio.run(run())
