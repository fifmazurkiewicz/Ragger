"""RG-CITATION-SCHEMA: a citation is structured data, never a string to parse.
Expected behavior from docs/api/search.openapi.yaml (Fragment, source.label)."""

import hashlib
from pathlib import Path
from uuid import UUID

import yaml

from ragger.answer_llm import AnswerSource
from ragger.contracts.search import Fragment, StagePos, Stages, source_for

ROOT = Path(__file__).parents[2]
SPEC = yaml.safe_load((ROOT / "docs/api/search.openapi.yaml").read_text())


def fragment(**changes):
    text = "Opłata za wypłatę z bankomatu za granicą wynosi 10 zł."
    data = dict(
        rank=1,
        chunk_id=str(UUID(int=1)),
        doc_id=str(UUID(int=2)),
        title="TOiP PKO BP",
        page=4,
        page_end=5,
        section="Opłaty",
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        text=text,
        score=0.9,
        source=source_for("TOiP PKO BP", 4),
        stages=Stages(
            bm25=StagePos(rank=1, score=1.0),
            knn=StagePos(rank=1, score=1.0),
            rrf=StagePos(rank=1, score=1.0),
        ),
    )
    data.update(changes)
    return Fragment(**data)


def test_citation_fields_are_separate_from_the_display_label():
    f = fragment()
    dumped = f.model_dump()
    # the bot reads page/section/version from fields, not from the label
    assert (dumped["title"], dumped["page"], dumped["page_end"]) == (
        "TOiP PKO BP",
        4,
        5,
    )
    assert dumped["section"] == "Opłaty" and len(dumped["content_hash"]) == 64
    assert f.source.label == "TOiP PKO BP, s. 4"  # display text unchanged for clients


def test_content_hash_is_the_version_of_the_cited_text():
    text = fragment().text
    assert fragment().content_hash == hashlib.sha256(text.encode()).hexdigest()
    changed = "Opłata wynosi 12 zł."
    assert (
        fragment(
            text=changed, content_hash=hashlib.sha256(changed.encode()).hexdigest()
        ).content_hash
        != fragment().content_hash
    )


def test_fragment_rejects_a_malformed_version():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        fragment(content_hash="not-a-hash")


def test_published_contract_lists_the_citation_fields():
    schema = SPEC["components"]["schemas"]["Fragment"]
    runtime = Fragment.model_json_schema()
    for name in ("title", "page", "page_end", "section", "content_hash", "chunk_id"):
        assert name in schema["properties"] and name in runtime["properties"], name
    assert "content_hash" in schema["required"]
    assert "nie parsować" in schema["properties"]["source"]["description"]


def test_answer_sources_carry_the_same_structured_fields():
    source = AnswerSource(
        citation=1,
        chunk_id="c",
        doc_id="d",
        title="T",
        page=4,
        page_end=5,
        section="S",
        content_hash="a" * 64,
    )
    assert source.model_dump()["page_end"] == 5
    assert (
        AnswerSource(citation=1, chunk_id="c", doc_id="d", title="T", page=1).section
        is None
    )
