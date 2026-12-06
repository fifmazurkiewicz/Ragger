from ragger_bench.evidence_review import review
from ragger_bench.models import GoldenCase, Manifest
from ragger_bench.quality_gate import ranked_pages
from ragger_bench.store import save_pages

from .conftest import Corpus, lookup_case


def test_query_is_plain_text_and_ties_are_stable() -> None:
    pages = [("a", 1, "opłata roczna"), ("b", 2, "opłata roczna"), ("c", 1, "karta")]
    assert [f.doc_id for f in ranked_pages('opłata " *', pages)] == ["a", "b"]
    assert ranked_pages("*", pages) == []


def test_review_deleted_and_revised_pages(corpus: Corpus) -> None:
    old = Manifest(documents=corpus.docs)
    case = GoldenCase.model_validate(lookup_case())
    doc = old.by_ref()["ing-toip"]
    revised = Manifest(documents=[doc.model_copy(update={"sha256": "1" * 64})])
    assert review(old, revised, [case], corpus.pages) == []
    assert review(old, revised, [case], None)[0]["reason"] == "verify_new_version"
    save_pages(corpus.paths.pages_dir, doc.id, {1: "nowe opłaty"})
    assert review(old, revised, [case], corpus.pages)[0]["reason"] == "quote_missing"
    assert review(old, Manifest(documents=[]), [case], None) == [
        {"case": case.id, "document": doc.id, "page": 1, "reason": "document_missing"}
    ]
