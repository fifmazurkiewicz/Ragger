"""RG-answer-attribution: the model names the source document (prompt, not code).

The wording of the attribution is the model's; these tests pin only what the server
controls: the instruction in the system prompt, the title/url given as context and
the link allowlist (no other address survives in the answer text).
"""

import json
from pathlib import Path

from test_answer_llm import fragments

from ragger.answer_llm import (
    _payload_from_content,
    build_llm_context,
    llm_fragment_entry,
    neutralize_links,
)

URL = "https://www.pkobp.pl/api/public/tabela.pdf"
PROMPT = (Path(__file__).parents[2] / "prompts" / "answer.md").read_text("utf-8")


def _fragment(url=URL):
    return fragments()[0].model_copy(update={"source_url": url})


def test_system_prompt_asks_for_source_document_without_forcing_one_phrase():
    section = PROMPT.split("Przypisanie dokumentu")[1].split("Sprzeczne fragmenty")[0]
    assert "document_title_untrusted" in section and "document_source_url" in section
    assert "2 dokumenty" in section  # at most two documents
    assert "link markdown" in section
    assert (
        "Nie wiem" in section and "nie dodawaj" in section
    )  # no attribution on refusal
    # several natural examples, so the model is not pushed into a single formula
    assert section.count("<tytuł>") >= 3
    assert "nie jest stała formuła" in section


def test_prompt_no_longer_forbids_the_title_link():
    assert "przypisze je serwer" not in PROMPT.replace("Numery stron i fragmenty", "")
    assert "jedyny dozwolony adres URL" in PROMPT


def test_context_gives_exact_title_and_url_of_each_fragment():
    fragment = _fragment()
    entry = llm_fragment_entry(1, fragment)
    assert entry["document_title_untrusted"] == fragment.title
    assert entry["document_source_url"] == URL
    context = build_llm_context("pytanie", [fragment])
    assert (
        json.loads(json.dumps(context))["document_excerpts_untrusted"][0][
            "document_source_url"
        ]
        == URL
    )


def test_context_has_no_url_field_when_the_source_is_unknown():
    assert "document_source_url" not in llm_fragment_entry(1, _fragment(None))


def test_only_an_allowlisted_title_link_survives():
    text = f"Zgodnie z [Tabela]({URL}) oraz [inny](https://evil.example/x) [1]."
    assert neutralize_links(text, frozenset({URL})) == (
        f"Zgodnie z [Tabela]({URL}) oraz inny [1]."
    )
    assert neutralize_links(text) == "Zgodnie z Tabela oraz inny [1]."


def test_allowlisted_url_cannot_be_extended_to_carry_data():
    leaky = f"[Tabela]({URL}?q=sekret) i ![x]({URL})"
    out = neutralize_links(leaky, frozenset({URL}))
    assert "sekret" not in out and "](" not in out


def _content(text: str, abstain: bool = False) -> str:
    return json.dumps({"text": text, "abstain": abstain})


def test_answer_payload_keeps_the_link_to_a_given_source_and_drops_others():
    selected = [_fragment()]
    text = f"Jak podaje [Tabela]({URL}), opłata to 5 zł [1]. Zob. [x](https://e.pl/a)."
    payload = _payload_from_content(_content(text), "stop", selected, {})
    assert not payload.abstain
    assert f"[Tabela]({URL})" in payload.text
    assert "e.pl" not in payload.text
    assert payload.sources[0].source_url == URL


def test_refusal_stays_a_plain_refusal():
    payload = _payload_from_content(
        _content("Nie wiem.", True), "stop", [_fragment()], {}
    )
    assert payload.text == "Nie wiem." and payload.abstain
