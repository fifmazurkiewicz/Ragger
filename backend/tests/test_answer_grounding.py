"""Fail-closed grounding before the answer LLM (BLIK / salient term in evidence)."""

from test_answer_llm import fragments
from test_drex import candidate
from test_search_api import frames
from test_search_auth import authenticated  # noqa: F401

from ragger.answer_grounding import (
    grounding_requires_abstention,
    missing_grounding_terms,
    salient_query_terms,
)
from ragger.answer_llm import AnswerPayload
from ragger.search import Retrieval


def test_salient_terms_include_blik():
    assert "blik" in salient_query_terms("ile kosztuje przelew blik?")


def test_missing_blik_in_sepa_chunks():
    transfer = fragments()[0].model_copy(
        update={
            "text": (
                "Przelew SEPA w euro: prowizja 9,90 PLN. "
                "Przelew wewnętrzny w PKO: 0 PLN."
            ),
            "title": "Taryfa — przelewy",
        }
    )
    missing = missing_grounding_terms("ile kosztuje przelew blik?", [transfer])
    assert missing == frozenset({"blik"})
    assert grounding_requires_abstention("ile kosztuje przelew blik?", [transfer])


def test_blik_in_evidence_allows_answer():
    chunk = fragments()[0].model_copy(
        update={"text": "Przelew na telefon BLIK: 0 PLN do 500 zł dziennie."}
    )
    assert missing_grounding_terms("ile kosztuje przelew blik?", [chunk]) == frozenset()


def test_sorbet_typo_grounds_on_sorbnet_chunk():
    chunk = fragments()[0].model_copy(
        update={
            "text": "Przelew SEPA: 9,90 PLN. Przelew SORBNET 2: 45,00 PLN.",
            "title": "Taryfa — przelewy",
        }
    )
    query = "ile kosztuje przelew sepa z sorbet 2?"
    assert missing_grounding_terms(query, [chunk]) == frozenset()
    assert not grounding_requires_abstention(query, [chunk])


class Generator:
    def __init__(self):
        self.calls = 0

    async def generate(self, query, fragments):
        self.calls += 1
        return AnswerPayload(text="Wymyślona opłata [1]", abstain=False)


def test_answer_abstains_when_blik_missing_from_fragments(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    hit = candidate("alice").point

    class Pipeline:
        async def retrieve(self, *args):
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
    assert generator.calls == 0
    assert answer["abstain"] is True
    assert answer["text"] == "Nie wiem."
    assert answer["sources"] == []
