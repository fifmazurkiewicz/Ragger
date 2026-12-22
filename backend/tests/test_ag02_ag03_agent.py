"""AG-02 search loop and AG-03 grounding check: opt-in, bounded, soft-failing."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_decisions import candidate
from test_search_auth import authenticated  # noqa: F401

from ragger.agent import verify_grounding
from ragger.answer_llm import AnswerPayload, AnswerSource
from ragger.contracts.search import Fragment, SearchRequest
from ragger.decisions import DecisionUnavailable
from ragger.main import create_app
from ragger.search import Retrieval


class _Pipeline:
    """Hits per query; the decider keeps every hit and judges sufficiency per query."""

    def __init__(self, hits: dict[str, list[str]], sufficiency: dict[str, float]):
        self.hits = hits
        self.sufficiency = sufficiency
        self.seen: list[str] = []
        self.judged: list[str] = []
        self.decisions = self
        self.unavailable = False

    async def retrieve(self, query, principal, scope, **_):  # noqa: ANN001
        self.seen.append(query)
        points = [candidate(i).point for i in self.hits.get(query, [])]
        return Retrieval(points, [], [])

    def for_model(self, model):  # noqa: ANN001
        return self

    async def score_candidates(self, query, candidates):  # noqa: ANN001
        return {c.chunk_id: 0.95 for c in candidates}

    async def judge(self, query, prompts):  # noqa: ANN001
        if self.unavailable:
            raise DecisionUnavailable("provider_error")
        # The judged text carries the latest hits; map by which query produced them.
        self.judged.append(self.seen[-1])
        return {"sufficiency": self.sufficiency.get(self.seen[-1], 0.1)}


class _Rewriter:
    def __init__(self, refinements: list[str | None]):
        self.refinements = list(refinements)

    async def refine(self, question, current, titles):  # noqa: ANN001
        return self.refinements.pop(0) if self.refinements else None


def _search(tmp_path, monkeypatch, pipe, rewriter, **payload):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    with TestClient(create_app()) as client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(client)
        client.app.state.search = pipe
        client.app.state.query_rewriter = rewriter
        return client.post("/v1/search?debug=true", json=payload).json()


AGENT = {"search_loop": True}


def test_default_request_has_no_agent_and_runs_one_pass(tmp_path, monkeypatch):
    pipeline = _Pipeline({"opłata": ["a"]}, {})
    body = _search(
        tmp_path,
        monkeypatch,
        pipeline,
        _Rewriter(["inne"]),
        query="opłata",
        pipeline={"decider": "gemini_decisions"},
    )
    assert SearchRequest(query="x").pipeline is None
    assert pipeline.seen == ["opłata"] and pipeline.judged == []
    assert body["trace"].get("agent_loop") is None
    assert "agent" not in body["timings_ms"]


def test_loop_refines_until_sufficient_and_returns_that_step(tmp_path, monkeypatch):
    pipeline = _Pipeline(
        {"pytanie": ["a"], "lepsze zapytanie": ["b", "c"]},
        {"pytanie": 0.2, "lepsze zapytanie": 0.9},
    )
    body = _search(
        tmp_path,
        monkeypatch,
        pipeline,
        _Rewriter(["lepsze zapytanie"]),
        query="pytanie",
        pipeline={"agent": AGENT, "decider": "gemini_decisions"},
    )
    assert pipeline.seen == ["pytanie", "lepsze zapytanie"]
    steps = body["trace"]["agent_loop"]
    assert [(s["step"], s["hits"], s["sufficient"]) for s in steps] == [
        (1, 1, False),
        (2, 2, True),
    ]
    assert steps[0]["refined_query"] == "lepsze zapytanie"
    assert body["trace"]["agent_loop_chosen_step"] == 2
    assert len(body["results"]) == 2
    assert body["rewritten_query"] == "lepsze zapytanie"
    assert body["timings_ms"]["agent"] > 0


def test_loop_stops_at_three_steps_and_keeps_best_step(tmp_path, monkeypatch):
    pipeline = _Pipeline(
        {"q": ["a"], "q2": ["b", "c"], "q3": ["d"]},
        {"q": 0.1, "q2": 0.6, "q3": 0.3},
    )
    body = _search(
        tmp_path,
        monkeypatch,
        pipeline,
        _Rewriter(["q2", "q3", "q4"]),
        query="q",
        pipeline={"agent": AGENT, "decider": "gemini_decisions"},
    )
    assert pipeline.seen == ["q", "q2", "q3"]  # never a 4th search
    assert body["trace"]["agent_loop_chosen_step"] == 2
    assert len(body["results"]) == 2


def test_judge_unavailable_stops_after_first_step_and_keeps_results(
    tmp_path, monkeypatch
):
    pipeline = _Pipeline({"q": ["a"]}, {})
    pipeline.unavailable = True
    body = _search(
        tmp_path,
        monkeypatch,
        pipeline,
        _Rewriter(["x"]),
        query="q",
        pipeline={"agent": AGENT, "decider": "gemini_decisions"},
    )
    assert pipeline.seen == ["q"]
    assert body["trace"]["agent_loop"][0]["sufficiency"] is None
    assert len(body["results"]) == 1


def test_repeated_or_missing_refinement_stops(tmp_path, monkeypatch):
    pipeline = _Pipeline({"q": ["a"]}, {})
    _search(
        tmp_path,
        monkeypatch,
        pipeline,
        _Rewriter(["q"]),
        query="q",
        pipeline={"agent": AGENT, "decider": "gemini_decisions"},
    )
    assert pipeline.seen == ["q"]


def test_empty_first_pass_is_refined_without_judge_call(tmp_path, monkeypatch):
    pipeline = _Pipeline({"q2": ["a"]}, {"q2": 0.9})
    body = _search(
        tmp_path,
        monkeypatch,
        pipeline,
        _Rewriter(["q2"]),
        query="q",
        pipeline={"agent": AGENT, "decider": "gemini_decisions"},
    )
    assert pipeline.seen == ["q", "q2"]
    assert pipeline.judged == ["q2"]
    assert body["abstain"] is False


def test_unknown_agent_field_is_rejected():
    with pytest.raises(ValidationError):
        SearchRequest(query="x", pipeline={"agent": {"search_loop": True, "bogus": 1}})


# ---- AG-03 -----------------------------------------------------------------


def _fragments() -> list[Fragment]:
    out = []
    for i in ("a", "b"):
        c = candidate(i).point.payload
        out.append(
            Fragment.model_validate(
                {
                    "rank": len(out) + 1,
                    "chunk_id": c["chunk_id"],
                    "doc_id": c["doc_id"],
                    "title": c["title"],
                    "page": c["page"],
                    "content_hash": c["content_hash"],
                    "text": c["text"],
                    "score": 0.9,
                    "source": {"label": "x"},
                    "stages": {
                        "bm25": {"rank": 1, "score": 1},
                        "knn": {"rank": 1, "score": 1},
                        "rrf": {"rank": 1, "score": 1},
                    },
                }
            )
        )
    return out


def _answer(text: str) -> AnswerPayload:
    frags = _fragments()
    return AnswerPayload(
        text=text,
        abstain=False,
        sources=[
            AnswerSource(
                citation=i,
                chunk_id=f.chunk_id,
                doc_id=f.doc_id,
                title=f.title,
                page=f.page,
            )
            for i, f in enumerate(frags, 1)
        ],
    )


class _Judge:
    def __init__(self, scores: dict[str, float] | None):
        self.scores = scores

    async def judge(self, query, prompts):  # noqa: ANN001
        if self.scores is None:
            raise DecisionUnavailable("provider_error")
        return {k: self.scores[k] for k in prompts}


def _verify(judge, text):
    return asyncio.run(verify_grounding(judge, "q", _answer(text), _fragments()))


def test_unsupported_sentence_is_removed_with_its_source():
    out = _verify(
        _Judge({"0": 0.95, "1": 0.2}),
        "Opłata wynosi 5 zł [1]. Karta jest bezpłatna na zawsze [2].",
    )
    assert out.text == "Opłata wynosi 5 zł [1]."
    assert [s.citation for s in out.sources] == [1]
    assert out.grounding.checked == 2
    assert out.grounding.removed == ["Karta jest bezpłatna na zawsze."]
    assert out.abstain is False


def test_fully_supported_answer_is_untouched():
    text = "Opłata wynosi 5 zł [1]. Dotyczy kont osobistych [2]."
    out = _verify(_Judge({"0": 0.9, "1": 0.8}), text)
    assert out.text == text and out.grounding.removed == []


def test_nothing_supported_gives_i_dont_know():
    out = _verify(_Judge({"0": 0.1, "1": 0.3}), "A [1]. B [2].")
    assert (out.text, out.abstain, out.sources) == ("Nie wiem.", True, [])
    assert len(out.grounding.removed) == 2


def test_judge_unavailable_keeps_answer_and_flags_it():
    text = "Opłata wynosi 5 zł [1]."
    out = _verify(_Judge(None), text)
    assert out.text == text and "grounding_skipped" in out.degraded


def test_abstaining_answer_is_not_checked():
    out = asyncio.run(verify_grounding(_Judge({}), "q", AnswerPayload(), _fragments()))
    assert out.grounding is None and out.abstain is True


# ---- /v1/answer wiring ---------------------------------------------------------


def _answer_client(authenticated, scores):  # noqa: ANN001, F811
    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Decisions:
        def for_model(self, model):  # noqa: ANN001
            return self

        async def score_candidates(self, query, candidates):  # noqa: ANN001
            return {c.chunk_id: 0.95 for c in candidates}

        async def judge(self, query, prompts):  # noqa: ANN001
            return {k: scores[int(k)] for k in prompts}

    class Pipeline:
        reranker = None
        decisions = Decisions()

        async def retrieve(self, *args, **_):
            return Retrieval([hit], [], [])

    class Generator:
        async def generate(self, query, fragments):  # noqa: ANN001
            return AnswerPayload(
                text="Opłata to 5 zł [1]. Konto jest za darmo [1].",
                abstain=False,
                sources=[
                    AnswerSource(
                        citation=1,
                        chunk_id=fragments[0].chunk_id,
                        doc_id=fragments[0].doc_id,
                        title=fragments[0].title,
                        page=fragments[0].page,
                    )
                ],
            )

    client.app.state.search = Pipeline()
    client.app.state.answer_generator = Generator()
    client.app.state.query_router = None
    return client, {"Authorization": f"Bearer {key.key}"}


def _answer_event(response):
    from test_search_api import frames

    return [d for n, d in frames(response.text) if n == "answer"][0]


def test_answer_verify_grounding_removes_unsupported_sentence(authenticated):  # noqa: F811
    client, headers = _answer_client(authenticated, [0.9, 0.1])
    r = client.post(
        "/v1/answer",
        headers=headers,
        json={
            "query": "ile kosztuje?",
            "pipeline": {
                "decider": "gemini_decisions",
                "agent": {"verify_grounding": True},
            },
        },
    )
    answer = _answer_event(r)
    assert answer["text"] == "Opłata to 5 zł [1]."
    assert answer["grounding"]["removed"] == ["Konto jest za darmo."]


def test_answer_without_agent_is_unchanged(authenticated):  # noqa: F811
    client, headers = _answer_client(authenticated, [0.0, 0.0])
    answer = _answer_event(
        client.post(
            "/v1/answer",
            headers=headers,
            json={
                "query": "ile kosztuje?",
                "pipeline": {"decider": "gemini_decisions"},
            },
        )
    )
    assert answer["text"] == "Opłata to 5 zł [1]. Konto jest za darmo [1]."
    assert answer["grounding"] is None


def test_citation_after_period_and_list_markers_are_not_own_claims():
    from ragger.agent import split_sentences

    assert split_sentences("Opłata to 5 zł. [1] Druga rzecz.") == [
        "Opłata to 5 zł. [1]",
        "Druga rzecz.",
    ]
    assert split_sentences("Warunki:\n1.\nPierwszy punkt [1]") == [
        "Warunki:",
        "1. Pierwszy punkt [1]",
    ]


def test_kept_uncited_sentences_keep_original_sources():
    out = _verify(_Judge({"0": 0.9, "1": 0.1}), "Opłata wynosi 5 zł. Wymyślone [2].")
    assert out.text == "Opłata wynosi 5 zł." and len(out.sources) == 2
