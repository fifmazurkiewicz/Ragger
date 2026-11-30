import asyncio

import httpx
import pytest

from ragger.config import Settings
from ragger.prompt_loader import PromptLoader, repo_prompts_dir


def test_read_answer_prompt_from_repo():
    text = repo_prompts_dir().joinpath("answer.md").read_text(encoding="utf-8").strip()
    loader = PromptLoader(Settings(), httpx.AsyncClient())
    assert loader.read_repo("answer") == text
    assert "Nie wiem." in text


def test_get_falls_back_to_repo_without_langfuse_keys():
    async def run():
        def handle(request: httpx.Request) -> httpx.Response:
            pytest.fail("Langfuse must not be called without keys")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            loader = PromptLoader(Settings(), client)
            text = await loader.get("answer")
            assert "cytatami [n]" in text
            assert await loader.get("answer") == text

    asyncio.run(run())


def test_get_uses_repo_when_langfuse_errors():
    calls: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(503)

    async def run():
        settings = Settings(
            langfuse_public_key="pk-test",
            langfuse_secret_key="sk-test",
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            loader = PromptLoader(settings, client)
            text = await loader.get("answer")
        assert calls
        assert "api/public/v2/prompts/answer" in calls[0]
        assert "Nie używaj wiedzy zewnętrznej" in text

    asyncio.run(run())


def test_get_uses_override_before_repo():
    async def run():
        def handle(_request: httpx.Request) -> httpx.Response:
            pytest.fail("no HTTP when override present")

        overrides = {"answer": "  DB override body  "}

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            loader = PromptLoader(
                Settings(), client, override_get=lambda n: overrides.get(n)
            )
            assert await loader.get("answer") == "DB override body"
            assert await loader.get("answer") == "DB override body"

    asyncio.run(run())
