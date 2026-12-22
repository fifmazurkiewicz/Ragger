"""Answer path: retrieval fragments reach the LLM without lexical term gating."""

from test_decisions import candidate
from test_search_api import frames
from test_search_auth import authenticated  # noqa: F401

from ragger.answer_llm import AnswerComplete, AnswerPayload
from ragger.search import Retrieval


class Generator:
    def __init__(self):
        self.calls = 0

    async def generate(self, query, fragments):
        self.calls += 1
        return AnswerPayload(text="Wymyślona opłata [1]", abstain=False)

    async def generate_stream(self, query, fragments):
        self.calls += 1
        yield AnswerComplete(AnswerPayload(text="Wymyślona opłata [1]", abstain=False))


def test_answer_calls_llm_when_salient_term_missing_from_fragments(authenticated):  # noqa: F811
    """BLIK in the query but SEPA-only chunks must not hard-abstain before the LLM."""
    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        reranker = None

        async def retrieve(self, *args, **kwargs):
            return Retrieval([hit], [], [])

    generator = Generator()
    client.app.state.search = Pipeline()
    client.app.state.answer_generator = generator
    client.app.state.query_router = None

    response = client.post(
        "/v1/answer",
        headers={"Authorization": f"Bearer {key.key}"},
        json={"query": "ile kosztuje przelew blik?"},
    )
    assert response.status_code == 200
    events = frames(response.text)
    fragments_event, answer, _ = (data for _, data in events)
    assert len(fragments_event["results"]) >= 1
    assert generator.calls == 1
    assert answer["abstain"] is False
    assert answer["text"] == "Wymyślona opłata [1]"


def test_sorbet_typo_with_sepa_chunk_reaches_llm(authenticated):  # noqa: F811
    """Literówka „sorbet” przy chunku SORBNET nie blokuje ścieżki odpowiedzi."""
    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        reranker = None

        async def retrieve(self, *args, **kwargs):
            return Retrieval([hit], [], [])

    generator = Generator()
    client.app.state.search = Pipeline()
    client.app.state.answer_generator = generator
    client.app.state.query_router = None

    response = client.post(
        "/v1/answer",
        headers={"Authorization": f"Bearer {key.key}"},
        json={"query": "ile kosztuje przelew sepa z sorbet 2?"},
    )
    assert response.status_code == 200
    _, answer, _ = (data for _, data in frames(response.text))
    assert generator.calls == 1
    assert answer["abstain"] is False
