"""API-08: weak evidence skips the answer LLM (opt-in, Cohere scores only)."""

import pytest
from test_answer_llm import fragments
from test_search_api import frames
from test_search_auth import authenticated  # noqa: F401  (fixture)

from ragger.answer_api import _below_abstain_threshold
from ragger.answer_llm import AnswerComplete, AnswerPayload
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
    from test_drex import candidate

    from ragger.search import Retrieval

    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        reranker = None if rerank_score is None else Reranker(rerank_score)

        async def retrieve(self, *args):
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
