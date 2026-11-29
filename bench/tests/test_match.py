"""Evidence ↔ search fragment matching (QA-05)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from ragger_bench.match import (
    EvidenceMatchResult,
    MissReason,
    match_any_evidence,
    match_evidence,
)
from ragger_bench.models import Evidence
from ragger_bench.search import SearchFragment
from ragger_bench.store import load_manifest

from .conftest import ING_P1, ING_P2, MBANK_P1, Corpus

GOLDEN_V1 = Path(__file__).resolve().parent.parent / "golden" / "golden-v1.yaml"
MANIFEST = Path(__file__).resolve().parent.parent / "corpus" / "manifest.yaml"


def _frag(doc: str, page: int, text: str, page_end: int | None = None) -> SearchFragment:
    return SearchFragment(doc_id=doc, page=page, page_end=page_end, text=text)


def _ev(doc: str, page: int, quote: str) -> Evidence:
    return Evidence(doc=doc, page=page, quote=quote)


def test_hit_on_full_page_chunk(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 1, "Wypłata gotówki z bankomatu za granicą")
    fragment = _frag("ing-toip", 1, ING_P1)
    result = match_evidence(evidence, fragment, corpus.refs)
    assert result == EvidenceMatchResult(True, None)


def test_table_pipe_normalization(corpus: Corpus) -> None:
    evidence = _ev("mbank-fid", 1, "bankomatu za granicą | 2% min. 5 zł")
    fragment = _frag("mbank-fid", 1, MBANK_P1)
    assert match_evidence(evidence, fragment, corpus.refs).hit


def test_page_end_span_accepts_evidence_page(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 2, "15 dni roboczych")
    fragment = _frag("ing-toip", 1, ING_P1 + ING_P2, page_end=2)
    assert match_evidence(evidence, fragment, corpus.refs).hit


def test_evidence_page_outside_chunk_range(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 3, "Wydanie karty")
    fragment = _frag("ing-toip", 1, ING_P1, page_end=2)
    result = match_evidence(evidence, fragment, corpus.refs)
    assert result.miss_reason is MissReason.PAGE_OUT_OF_RANGE


def test_wrong_document(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 1, "Wypłata gotówki z bankomatu za granicą")
    fragment = _frag("mbank-fid", 1, MBANK_P1)
    result = match_evidence(evidence, fragment, corpus.refs)
    assert result.miss_reason is MissReason.WRONG_DOCUMENT


def test_quote_missing_from_fragment_text(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 1, "Wypłata gotówki z bankomatu za granicą")
    fragment = _frag("ing-toip", 1, "| Inna usługa | 99 zł |")
    result = match_evidence(evidence, fragment, corpus.refs)
    assert result.miss_reason is MissReason.QUOTE_NOT_FOUND


def test_empty_fragment_text(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 3, "anything long enough here")
    fragment = _frag("ing-toip", 3, "   ")
    result = match_evidence(evidence, fragment, corpus.refs)
    assert result.miss_reason is MissReason.EMPTY_FRAGMENT_TEXT


def test_quote_split_across_chunks_does_not_hit_single_fragment(corpus: Corpus) -> None:
    quote = "Wypłata gotówki z bankomatu za granicą"
    left, _, right = quote.partition("bankomatu ")
    evidence = _ev("ing-toip", 1, quote)
    fragments = [
        _frag("ing-toip", 1, ING_P1.replace(quote, left)),
        _frag("ing-toip", 1, right + " | 3% wartości, min. 10 zł |"),
    ]
    for frag in fragments:
        assert not match_evidence(evidence, frag, corpus.refs).hit
    assert (
        match_any_evidence(evidence, fragments, corpus.refs).miss_reason
        is MissReason.QUOTE_NOT_FOUND
    )


def test_doc_id_uuid_mapping(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 1, "Zastrzeżenie karty")
    uuid = "11111111-1111-4111-8111-111111111111"

    def doc_map(doc_id: str) -> str | None:
        return "ing-toip" if doc_id == uuid else None

    fragment = _frag(uuid, 1, ING_P1)
    assert match_evidence(evidence, fragment, corpus.refs, doc_id_map=doc_map).hit


def test_evidence_doc_by_manifest_file_path(corpus: Corpus) -> None:
    evidence = _ev("pdf/ing-toip.pdf", 1, "Zastrzeżenie karty")
    fragment = _frag("ing-toip", 1, ING_P1)
    assert match_evidence(evidence, fragment, corpus.refs).hit


def test_match_any_prefers_hit_among_fragments(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 1, "Wydanie karty")
    fragments = [
        _frag("ing-toip", 1, "Bez tego cytatu"),
        _frag("ing-toip", 1, ING_P1),
    ]
    assert match_any_evidence(evidence, fragments, corpus.refs).hit


def test_no_fragments(corpus: Corpus) -> None:
    evidence = _ev("ing-toip", 1, "Wydanie karty")
    result = match_any_evidence(evidence, [], corpus.refs)
    assert result.miss_reason is MissReason.NO_FRAGMENTS


def _golden_evidence_cases() -> list[tuple[str, dict[str, Any]]]:
    data = yaml.safe_load(GOLDEN_V1.read_text(encoding="utf-8"))
    out: list[tuple[str, dict[str, Any]]] = []
    for case in data.get("cases") or []:
        if case.get("must_abstain"):
            continue
        for i, ev in enumerate(case.get("expected_evidence") or []):
            out.append((f"{case['id']}[{i}]", ev))
    return out


@pytest.fixture(scope="module")
def manifest_refs() -> dict[str, Any]:
    return load_manifest(MANIFEST).by_ref()


@pytest.mark.parametrize(("case_id", "raw_ev"), _golden_evidence_cases())
def test_golden_v1_quote_in_synthetic_fragment(
    manifest_refs: dict[str, Any], case_id: str, raw_ev: dict[str, Any]
) -> None:
    evidence = Evidence.model_validate(raw_ev)
    chunk_text = f"… kontekst …\n{evidence.quote}\n… koniec …"
    fragment = SearchFragment(doc_id=evidence.doc, page=evidence.page, text=chunk_text)
    result = match_evidence(evidence, fragment, manifest_refs)
    assert result.hit, f"{case_id}: {result.miss_reason}"
