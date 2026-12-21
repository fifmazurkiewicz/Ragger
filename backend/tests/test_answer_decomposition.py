"""RT-04 API behavior with offline external boundaries."""

import hashlib

import pytest
from test_answer_gate import FixedRouter, auth
from test_drex import candidate
from test_search_api import frames

from ragger.answer_llm import AnswerComplete, AnswerPayload, AnswerSource, AnswerToken
from ragger.router import RouterDecision
from ragger.search import Retrieval

pytest_plugins = ["test_search_auth"]
QUERY = "Jakie są opłaty i warunki?"
PARTS = ["Jakie są opłaty?", "Jakie są warunki?", "Jakie są limity?"]


class Decomposer:
    def __init__(self, parts):
        self.parts = parts

    async def decompose(self, query):
        return self.parts


class Router:
    def __init__(self, labels=None):
        self.labels = labels or {}

    async def classify(self, query):
        return RouterDecision(
            label=self.labels.get(query, "decompose" if query == QUERY else "retrieve"),
            source="drex",
        )


def setup(client, parts, *, empty=(), labels=None, broken=()):
    hits = {q: candidate("alice").point for q in parts}
    for i, hit in enumerate(hits.values(), 1):
        hit.payload["text"] = f"Dowód {i}"
        hit.payload["content_hash"] = hashlib.sha256(
            hit.payload["text"].encode()
        ).hexdigest()

    class Pipeline:
        async def retrieve(self, query, principal, scope=None, **kwargs):
            assert principal.kind == "api_key"
            if query in broken:
                raise RuntimeError("synthetic-private-provider-error")
            return Retrieval([] if query in empty else [hits[query]], [], [])

    class Generator:
        async def generate(self, query, fragments):
            f = fragments[0]
            return AnswerPayload(
                text=f"{f.text} [1]",
                abstain=False,
                sources=[
                    AnswerSource(
                        citation=1,
                        chunk_id=f.chunk_id,
                        doc_id=f.doc_id,
                        title=f.title,
                        page=f.page,
                    )
                ],
            )

        async def generate_stream(self, query, fragments):
            yield AnswerToken("UNVALIDATED [")
            yield AnswerToken("1]")
            yield AnswerComplete(await self.generate(query, fragments))

    client.app.state.query_router = Router(labels)
    client.app.state.question_decomposer = Decomposer(parts)
    client.app.state.search = Pipeline()
    client.app.state.answer_generator = Generator()
    return hits


@pytest.mark.parametrize("count", [2, 3])
@pytest.mark.parametrize("stream_tokens", [False, True])
def test_parts_have_separate_evidence_and_unambiguous_sse_citations(
    authenticated, count, stream_tokens
):
    client, _, key, _ = authenticated
    hits = setup(client, PARTS[:count])
    response = client.post(
        "/v1/answer",
        headers=auth(key),
        json={"query": QUERY, "stream_tokens": stream_tokens},
    )
    assert response.status_code == 200
    events = frames(response.text)
    assert [n for n, _ in events] == ["fragments"] + (
        ["token"] * count if stream_tokens else []
    ) + ["answer", "done"]
    fragments, result, done = events[0][1], events[-2][1], events[-1][1]
    assert fragments["query_class"] == "decompose"
    assert [f["rank"] for f in fragments["results"]] == list(range(1, count + 1))
    assert [s["query"] for s in result["sections"]] == PARTS[:count]
    assert result["abstain"] is False
    assert [s["citation"] for s in result["sources"]] == list(range(1, count + 1))
    for i, section in enumerate(result["sections"], 1):
        assert section["text"] == f"Dowód {i} [1]"
        assert section["query_class"] == "retrieve"
        assert section["sources"][0]["chunk_id"] == str(hits[PARTS[i - 1]].id)
        assert section["sources"][0]["citation"] == 1
        assert f"Dowód {i} [{i}]" in result["text"]
    assert done["trace_id"] == fragments["trace_id"] == response.headers["x-trace-id"]
    if stream_tokens:
        assert "".join(d["text"] for n, d in events if n == "token") == result["text"]
        assert "UNVALIDATED" not in response.text


def test_abstention_and_refusal_are_local_and_one_turn_is_saved(authenticated):
    client, _, key, _ = authenticated
    setup(client, PARTS, empty=[PARTS[1]], labels={PARTS[2]: "refuse"})
    cid = client.post("/v1/conversations", headers=auth(key)).json()["conversation_id"]
    response = client.post(
        "/v1/answer", headers=auth(key), json={"query": QUERY, "conversation_id": cid}
    )
    result = frames(response.text)[-2][1]
    assert result["abstain"] is False
    assert [s["abstain"] for s in result["sections"]] == [False, True, True]
    assert result["sections"][1]["text"] == "Nie wiem."
    assert result["sections"][1]["sources"] == result["sections"][2]["sources"] == []
    assert result["sections"][2]["query_class"] == "refuse"
    turns = client.get(f"/v1/conversations/{cid}", headers=auth(key)).json()["items"]
    assert len(turns) == 1
    assert turns[0]["question"] == QUERY and turns[0]["answer"] == result["text"]


@pytest.mark.parametrize("single", [[QUERY], ["Zmodyfikowane pojedyncze pytanie"]])
def test_one_part_preserves_original_question_and_legacy_events(authenticated, single):
    client, _, key, _ = authenticated
    setup(client, [QUERY])
    client.app.state.question_decomposer = Decomposer(single)
    response = client.post("/v1/answer", headers=auth(key), json={"query": QUERY})
    events = frames(response.text)
    assert [n for n, _ in events] == ["fragments", "answer", "done"]
    assert events[0][1]["query_class"] == "retrieve"
    assert events[1][1]["text"] == "Na podstawie Test, dowód 1 [1]"
    assert "sections" not in events[1][1]


def test_foreign_scope_never_runs_decomposition(authenticated):
    client, _, key, _ = authenticated
    client.app.state.query_router = FixedRouter("decompose")

    class Forbidden:
        async def decompose(self, query):
            raise AssertionError("must reject scope before decomposition")

    client.app.state.question_decomposer = Forbidden()
    response = client.post(
        "/v1/answer",
        headers=auth(key),
        json={"query": QUERY, "scope": {"group_ids": ["foreign"]}},
    )
    assert response.status_code == 403


def test_section_retrieval_error_is_safe_and_does_not_save_partial_turn(authenticated):
    client, _, key, _ = authenticated
    setup(client, PARTS[:2], broken=[PARTS[1]])
    cid = client.post("/v1/conversations", headers=auth(key)).json()["conversation_id"]
    response = client.post(
        "/v1/answer", headers=auth(key), json={"query": QUERY, "conversation_id": cid}
    )
    assert response.status_code == 503
    assert response.json()["error"] == "index_unavailable"
    assert "synthetic-private" not in response.text
    assert (
        client.get(f"/v1/conversations/{cid}", headers=auth(key)).json()["items"] == []
    )


@pytest.mark.parametrize("mode", ["empty", "weak", "clarify"])
def test_all_sections_abstain_without_unsupported_claims(authenticated, mode):
    client, _, key, _ = authenticated
    setup(
        client,
        PARTS[:2],
        empty=PARTS[:2] if mode == "empty" else (),
        labels={q: "clarify" for q in PARTS[:2]} if mode == "clarify" else None,
    )
    if mode == "weak":
        from ragger.rerank import OpenRouterRerank

        class WeakReranker(OpenRouterRerank):
            _api_key = "synthetic"

            def __init__(self):
                pass

            async def score(self, query, candidates):
                return [(i, 0.1) for i in range(len(candidates))]

        client.app.state.search.reranker = WeakReranker()
        client.app.state.ragger.settings.answer_min_rerank_score = 0.5
    result = frames(
        client.post(
            "/v1/answer",
            headers=auth(key),
            json={"query": QUERY, "stream_tokens": True},
        ).text
    )[-2][1]
    assert result["abstain"] is True and result["sources"] == []
    assert all(s["abstain"] and s["sources"] == [] for s in result["sections"])
    assert "Dowód" not in result["text"]
    if mode != "clarify":
        assert [s["text"] for s in result["sections"]] == ["Nie wiem."] * 2


@pytest.mark.parametrize("failure", ["bad_json", "http", "timeout", "missing_key"])
def test_real_decomposer_failure_keeps_original_answer_offline(authenticated, failure):
    import asyncio

    import httpx

    from ragger.config import Settings
    from ragger.decompose import QuestionDecomposer
    from ragger.prompt_loader import PromptLoader

    client, _, key, _ = authenticated
    setup(client, [QUERY])

    def handle(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("synthetic", request=request)
        if failure == "http":
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"finish_reason": "stop", "message": {"content": "invalid-json"}}
                ]
            },
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    try:
        client.app.state.question_decomposer = QuestionDecomposer(
            http,
            "" if failure == "missing_key" else "synthetic",
            prompt_loader=PromptLoader(Settings(), http),
        )
        response = client.post("/v1/answer", headers=auth(key), json={"query": QUERY})
        events = frames(response.text)
        assert [n for n, _ in events] == ["fragments", "answer", "done"]
        assert events[1][1]["text"] == "Na podstawie Test, dowód 1 [1]"
        assert "sections" not in events[1][1]
    finally:
        asyncio.run(http.aclose())


def test_multiple_fragments_have_contiguous_global_ranks_and_scope(authenticated):
    client, _, key, gid = authenticated
    setup(client, PARTS[:2])
    hits = [candidate("alice").point for _ in range(2)]

    class ScopedPipeline:
        async def retrieve(self, query, principal, scope=None, **kwargs):
            assert principal.group_ids == (gid,)
            assert scope.group_ids == (gid,)
            return Retrieval(hits, [], [])

    client.app.state.search = ScopedPipeline()
    response = client.post(
        "/v1/answer",
        headers=auth(key),
        json={"query": QUERY, "top_k": 2, "scope": {"group_ids": [gid]}},
    )
    events = frames(response.text)
    assert [f["rank"] for f in events[0][1]["results"]] == [1, 2, 3, 4]
    result = events[-2][1]
    assert [s["citation"] for s in result["sources"]] == [1, 3]
    assert "[3]" in result["text"]


def test_nested_decompose_class_is_bounded_to_one_level(authenticated):
    client, _, key, _ = authenticated
    setup(client, PARTS[:2], labels={q: "decompose" for q in PARTS[:2]})
    result = frames(
        client.post("/v1/answer", headers=auth(key), json={"query": QUERY}).text
    )[-2][1]
    assert len(result["sections"]) == 2
    assert all(s["query_class"] == "decompose" for s in result["sections"])
    assert result["abstain"] is False


def test_abstaining_part_cannot_cite_other_parts_evidence(authenticated):
    client, _, key, _ = authenticated
    setup(client, PARTS[:2])
    original = client.app.state.answer_generator

    class MixedGenerator:
        async def generate(self, query, fragments):
            if query == PARTS[0]:
                return AnswerPayload(text="Nie wiem [2]", abstain=True)
            return await original.generate(query, fragments)

    client.app.state.answer_generator = MixedGenerator()
    result = frames(
        client.post("/v1/answer", headers=auth(key), json={"query": QUERY}).text
    )[-2][1]
    first, second = result["text"].split("2. Jakie są warunki?")
    assert "[2]" not in first
    assert "[2]" in second
    assert result["sources"][0]["citation"] == 2


def test_compound_follow_up_is_rewritten_once_then_decomposed(authenticated):
    client, _, key, _ = authenticated
    setup(client, PARTS[:2])

    class Rewriter:
        async def standalone(self, query, history):
            assert query == "A opłaty i warunki?"  # never rewrite standalone parts
            assert history[0].content == "Pytam o konto A"
            return QUERY

    client.app.state.query_rewriter = Rewriter()
    response = client.post(
        "/v1/answer",
        headers=auth(key),
        json={
            "query": "A opłaty i warunki?",
            "history": [{"role": "user", "content": "Pytam o konto A"}],
        },
    )
    result = frames(response.text)[-2][1]
    assert len(result["sections"]) == 2 and result["abstain"] is False
