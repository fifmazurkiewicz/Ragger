"""API-08: weak evidence skips the answer LLM (opt-in, Cohere scores only).
F4: an answer citing only weak evidence is replaced with "Nie wiem."."""

import pytest
from test_answer_llm import fragments
from test_search_api import frames
from test_search_auth import authenticated  # noqa: F401  (fixture)

from ragger.answer_api import _below_abstain_threshold
from ragger.answer_llm import AnswerComplete, AnswerPayload, AnswerSource
from ragger.config import Settings
from ragger.contracts.search import Fragment


def frag(rerank: float | None) -> Fragment:
    base = fragments()[0].model_dump()
    stages = base["stages"]
    stages["rerank"] = None if rerank is None else {"rank": 1, "score": rerank}
    return Fragment.model_validate({**base, "stages": stages})


@pytest.mark.parametrize(
    "scores,minimum,expected",
    [
        ([0.2, 0.3], 0.5, True),  # best 0.3 < 0.5
        ([0.2, 0.7], 0.5, False),  # best 0.7 passes
        ([0.5], 0.5, False),  # boundary passes
        ([0.2], None, False),  # off by default
        ([None], 0.5, False),  # rerank skipped: RRF scores are not comparable
        ([0.1, None], 0.5, False),  # mixed: do not guess
    ],
)
def test_threshold_decision(scores, minimum, expected):
    assert _below_abstain_threshold([frag(s) for s in scores], minimum) is expected


def test_setting_is_off_by_default_and_bounded(monkeypatch):
    monkeypatch.delenv("ANSWER_MIN_RERANK_SCORE", raising=False)
    assert Settings().answer_min_rerank_score is None
    monkeypatch.setenv("ANSWER_MIN_RERANK_SCORE", "0.35")
    assert Settings().answer_min_rerank_score == 0.35
    monkeypatch.setenv("ANSWER_MIN_RERANK_SCORE", "1.5")
    with pytest.raises(ValueError):
        Settings()


class Generator:
    def __init__(self):
        self.calls = 0

    async def generate(self, query, fragments):
        self.calls += 1
        return AnswerPayload(text="Odpowiedź [1]", abstain=False)

    async def generate_stream(self, query, fragments):
        self.calls += 1
        yield AnswerComplete(AnswerPayload(text="Odpowiedź [1]", abstain=False))


class Reranker:
    _api_key = "synthetic-key"

    def __init__(self, score):
        self._score = score

    async def score(self, query, candidates):
        return [(0, self._score)]


def run(authenticated, minimum, rerank_score):  # noqa: F811
    from test_decisions import candidate

    from ragger.search import Retrieval

    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        reranker = None if rerank_score is None else Reranker(rerank_score)

        async def retrieve(self, *args, **kwargs):
            return Retrieval([hit], [], [])

    generator = Generator()
    client.app.state.search = Pipeline()
    client.app.state.answer_generator = generator
    client.app.state.query_router = None
    client.app.state.ragger.settings = client.app.state.ragger.settings.model_copy(
        update={"answer_min_rerank_score": minimum}
    )
    response = client.post(
        "/v1/answer",
        headers={"Authorization": f"Bearer {key.key}"},
        json={"query": "Ile kosztuje przelew?"},
    )
    assert response.status_code == 200
    return frames(response.text), generator


def test_weak_evidence_abstains_without_calling_the_llm(authenticated):  # noqa: F811
    events, generator = run(authenticated, 0.5, 0.2)
    assert generator.calls == 0
    fragments_event, answer, _ = (data for _, data in events)
    assert len(fragments_event["results"]) == 1  # the evidence is still shown
    assert answer["abstain"] is True and answer["text"] == "Nie wiem."
    assert answer["sources"] == [] and answer["degraded"] == []


@pytest.mark.parametrize(
    "minimum,score", [(0.5, 0.8), (0.5, 0.5), (None, 0.01), (0.99, None)]
)
def test_strong_evidence_or_no_threshold_calls_the_llm(authenticated, minimum, score):  # noqa: F811
    """score None = no Cohere (RRF only): the threshold must not apply."""
    events, generator = run(authenticated, minimum, score)
    assert generator.calls == 1
    assert events[1][1]["text"] == "Odpowiedź [1]"


# F4: the pre-LLM gate passes on the best fragment, but the answer must also rest on
# at least one cited fragment at or above the threshold.
STRONG, WEAK = 0.8, 0.2


class CitingGenerator:
    """Synthetic model output that cites the given fragment numbers."""

    def __init__(self, cited):
        self.cited = cited

    def _payload(self, fragments):
        refs = " ".join(f"[{n}]" for n in self.cited)
        return AnswerPayload(
            text=f"Opłata wynosi 5 zł {refs}",
            abstain=False,
            sources=[
                AnswerSource(
                    citation=n,
                    chunk_id=fragments[n - 1].chunk_id,
                    doc_id=fragments[n - 1].doc_id,
                    title=fragments[n - 1].title,
                    page=fragments[n - 1].page,
                )
                for n in self.cited
            ],
            timings_ms={"llm_ms": 1.0},
        )

    async def generate(self, query, fragments):
        return self._payload(fragments)

    async def generate_stream(self, query, fragments):
        yield AnswerComplete(self._payload(fragments))


def run_cited(authenticated, cited, minimum=0.5, *, stream_tokens=False):  # noqa: F811
    from test_decisions import candidate

    from ragger.search import Retrieval

    client, _, key, _ = authenticated
    hits = [candidate("alice").point, candidate("alice").point]

    class TwoScores:
        _api_key = "synthetic-key"

        async def score(self, query, candidates):
            return [(0, STRONG), (1, WEAK)][: len(candidates)]

    class Pipeline:
        reranker = TwoScores()

        async def retrieve(self, *args, **kwargs):
            return Retrieval(hits, [], [])

    client.app.state.search = Pipeline()
    client.app.state.answer_generator = CitingGenerator(cited)
    client.app.state.query_router = None
    client.app.state.ragger.settings = client.app.state.ragger.settings.model_copy(
        update={"answer_min_rerank_score": minimum}
    )
    response = client.post(
        "/v1/answer",
        headers={"Authorization": f"Bearer {key.key}"},
        json={"query": "Ile kosztuje przelew?", "stream_tokens": stream_tokens},
    )
    assert response.status_code == 200
    events = frames(response.text)
    results = events[0][1]["results"]
    scores = [r["stages"]["rerank"]["score"] for r in results]
    assert scores == [STRONG, WEAK]  # [1] strong, [2] weak: the setup under test
    return dict(events)["answer"]


@pytest.mark.parametrize("stream_tokens", [False, True])
def test_answer_citing_only_weak_evidence_is_nie_wiem(authenticated, stream_tokens):  # noqa: F811
    answer = run_cited(authenticated, [2], stream_tokens=stream_tokens)
    assert answer["abstain"] is True
    assert answer["text"] == "Nie wiem."
    assert answer["sources"] == []
    assert "5 zł" not in answer["text"]


@pytest.mark.parametrize("cited", [[1], [1, 2]])
def test_answer_resting_on_strong_evidence_is_kept(authenticated, cited):  # noqa: F811
    answer = run_cited(authenticated, cited)
    assert answer["abstain"] is False
    assert [s["citation"] for s in answer["sources"]] == cited


def test_weak_citation_is_kept_when_threshold_is_off(authenticated):  # noqa: F811
    answer = run_cited(authenticated, [2], minimum=None)
    assert answer["abstain"] is False and answer["sources"][0]["citation"] == 2
