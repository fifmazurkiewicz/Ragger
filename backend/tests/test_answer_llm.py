import asyncio
import json

import httpx
import pytest
from test_drex import candidate

from ragger.answer_llm import OpenRouterAnswer, build_llm_context, llm_fragment_entry
from ragger.config import Settings
from ragger.contracts.search import Fragment
from ragger.prompt_loader import PromptLoader


def llm_answer(client: httpx.AsyncClient, api_key: str) -> OpenRouterAnswer:
    return OpenRouterAnswer(
        client,
        api_key,
        prompt_loader=PromptLoader(Settings(), client),
    )


def fragments(section: str | None = None):
    item = candidate("alice")
    c = item.point.payload
    return [
        Fragment.model_validate(
            {
                "rank": 1,
                "chunk_id": item.chunk_id,
                "doc_id": c["doc_id"],
                "title": c["title"],
                "page": c["page"],
                "section": section,
                "text": c["text"],
                "score": 0.9,
                "source": {"label": "Synthetic document"},
                "stages": {
                    k: {"rank": 1, "score": 0.9} for k in ["bm25", "knn", "rrf"]
                },
            }
        )
    ]


def test_llm_context_includes_parent_section_when_present():
    with_section = fragments("Opłaty › Wypłaty")
    assert llm_fragment_entry(1, with_section[0]) == {
        "id": 1,
        "text": "text",
        "parent_section": "Opłaty › Wypłaty",
    }
    without = fragments(None)
    assert llm_fragment_entry(1, without[0]) == {"id": 1, "text": "text"}
    assert build_llm_context("pytanie", with_section) == {
        "query": "pytanie",
        "fragments": [
            {
                "id": 1,
                "text": "text",
                "parent_section": "Opłaty › Wypłaty",
            }
        ],
    }


def test_llm_grounded_answer_and_trusted_sources():
    async def run():
        def handle(request):
            body = json.loads(request.content)
            assert body["model"] == "google/gemini-3.8-flash"
            assert body["max_tokens"] == 1000
            context = json.loads(body["messages"][1]["content"])
            assert context["query"] == "q"
            assert context["fragments"] == [{"id": 1, "text": "text"}]
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": json.dumps(
                                    {"text": "Odpowiedź [1]", "abstain": False}
                                )
                            },
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            items = fragments()
            result = await llm_answer(client, "synthetic-key").generate(
                "q", items
            )
        assert result.text == "Odpowiedź [1]" and not result.abstain
        assert result.sources[0].citation == 1
        assert result.sources[0].chunk_id == items[0].chunk_id
        assert result.sources[0].page == 1

    asyncio.run(run())


def test_generate_prompt_includes_parent_section_from_metadata():
    async def run():
        def handle(request):
            body = json.loads(request.content)
            context = json.loads(body["messages"][1]["content"])
            assert context["fragments"][0]["parent_section"] == "TOiP › Opłaty"
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": json.dumps(
                                    {"text": "OK [1]", "abstain": False}
                                )
                            },
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await llm_answer(client, "synthetic-key").generate(
                "q", fragments("TOiP › Opłaty")
            )
        assert not result.abstain

    asyncio.run(run())


@pytest.mark.parametrize("empty", [True, False])
def test_no_candidates_or_key_never_calls_provider(empty):
    async def run():
        def handle(request):
            pytest.fail("provider must not be called")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await llm_answer(
                client, "synthetic-key" if empty else ""
            ).generate("q", [] if empty else fragments())
        assert result.abstain and result.text == "Nie wiem."
        assert result.sources == []

    asyncio.run(run())


@pytest.mark.parametrize(
    "content",
    [
        '{"text":"Unsupported","abstain":false}',
        '{"text":"Wrong [2]","abstain":false}',
        '{"text":"","abstain":false}',
        '{"text":"Nie wiem.","abstain":true}',
        "not json",
    ],
)
def test_invalid_citations_or_refusal_abstains(content):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    200,
                    json={
                        "choices": [
                            {"finish_reason": "stop", "message": {"content": content}}
                        ]
                    },
                )
            )
        ) as client:
            result = await llm_answer(client, "synthetic-key").generate(
                "q", fragments()
            )
        assert result.abstain and result.text == "Nie wiem."
        assert result.sources == []

    asyncio.run(run())


@pytest.mark.parametrize(
    "failure", ["http", "timeout", "redirect", "malformed", "truncated"]
)
def test_provider_failure_is_safe_abstention(failure, caplog):
    calls = []
    secret = "synthetic-F11-private-provider-token"

    async def run():
        def handle(request):
            calls.append(request)
            if failure == "timeout":
                raise httpx.ReadTimeout(secret)
            if failure == "http":
                return httpx.Response(503, text=secret)
            if failure == "redirect":
                return httpx.Response(302, headers={"location": "https://foreign.test"})
            if failure == "malformed":
                return httpx.Response(200, json={"choices": []})
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "length",
                            "message": {
                                "content": '{"text":"Answer [1]","abstain":false}'
                            },
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await llm_answer(client, secret).generate(
                "private query", fragments()
            )
        assert result.abstain and result.text == "Nie wiem."
        assert result.degraded and result.sources == []
        assert secret not in result.model_dump_json() + caplog.text
        assert "private query" not in caplog.text

    asyncio.run(run())
    assert len(calls) == 1


@pytest.mark.parametrize(
    "text,cited", [("Piąty [5]", [5]), ("Drugi [2], pierwszy [1], drugi [2]", [1, 2])]
)
def test_five_fragment_cap_and_deduplicated_source_mapping(text, cited):
    async def run():
        items = [fragments()[0] for _ in range(6)]

        def handle(request):
            body = json.loads(request.content)
            context = json.loads(body["messages"][1]["content"])
            assert [f["id"] for f in context["fragments"]] == [1, 2, 3, 4, 5]
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": json.dumps({"text": text, "abstain": False})
                            },
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await llm_answer(client, "synthetic-key").generate(
                "q", items
            )
        assert not result.abstain and result.text == text
        assert [s.citation for s in result.sources] == cited
        assert [s.chunk_id for s in result.sources] == [
            items[i - 1].chunk_id for i in cited
        ]

    asyncio.run(run())
