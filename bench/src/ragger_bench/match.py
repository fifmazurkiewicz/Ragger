"""Match golden expected_evidence to /v1/search fragments (QA-05)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum

from .models import Evidence, ManifestEntry
from .normalize import contains_quote
from .search import SearchFragment

DocIdMap = Callable[[str], str | None]


class MissReason(StrEnum):
    WRONG_DOCUMENT = "wrong_document"
    PAGE_OUT_OF_RANGE = "page_out_of_range"
    QUOTE_NOT_FOUND = "quote_not_found"
    EMPTY_FRAGMENT_TEXT = "empty_fragment_text"
    NO_FRAGMENTS = "no_fragments"


@dataclass(frozen=True, slots=True)
class EvidenceMatchResult:
    hit: bool
    miss_reason: MissReason | None = None


def canonical_manifest_id(doc_ref: str, refs: dict[str, ManifestEntry]) -> str | None:
    entry = refs.get(doc_ref)
    return entry.id if entry else None


def fragment_manifest_id(fragment: SearchFragment, doc_id_map: DocIdMap | None) -> str:
    if doc_id_map is None:
        return fragment.doc_id
    mapped = doc_id_map(fragment.doc_id)
    return mapped if mapped is not None else fragment.doc_id


def page_covers(fragment: SearchFragment, evidence_page: int) -> bool:
    end = fragment.page_end if fragment.page_end is not None else fragment.page
    return fragment.page <= evidence_page <= end


def match_evidence(
    evidence: Evidence,
    fragment: SearchFragment,
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None = None,
) -> EvidenceMatchResult:
    if not fragment.text.strip():
        return EvidenceMatchResult(False, MissReason.EMPTY_FRAGMENT_TEXT)

    expected_doc = canonical_manifest_id(evidence.doc, refs)
    if expected_doc is None:
        return EvidenceMatchResult(False, MissReason.WRONG_DOCUMENT)

    frag_doc = fragment_manifest_id(fragment, doc_id_map)
    if frag_doc != expected_doc:
        return EvidenceMatchResult(False, MissReason.WRONG_DOCUMENT)

    if not page_covers(fragment, evidence.page):
        return EvidenceMatchResult(False, MissReason.PAGE_OUT_OF_RANGE)

    if not contains_quote(fragment.text, evidence.quote):
        return EvidenceMatchResult(False, MissReason.QUOTE_NOT_FOUND)

    return EvidenceMatchResult(True, None)


def match_any_evidence(
    evidence: Evidence,
    fragments: Iterable[SearchFragment],
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None = None,
) -> EvidenceMatchResult:
    frags = list(fragments)
    if not frags:
        return EvidenceMatchResult(False, MissReason.NO_FRAGMENTS)

    last: EvidenceMatchResult | None = None
    quote_miss: EvidenceMatchResult | None = None
    for fragment in frags:
        result = match_evidence(evidence, fragment, refs, doc_id_map=doc_id_map)
        if result.hit:
            return result
        last = result
        if result.miss_reason is MissReason.QUOTE_NOT_FOUND:
            quote_miss = result
    return quote_miss or last or EvidenceMatchResult(False, MissReason.NO_FRAGMENTS)


def match_all_evidence(
    evidence_items: Iterable[Evidence],
    fragments: Iterable[SearchFragment],
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None = None,
) -> list[EvidenceMatchResult]:
    frags = list(fragments)
    return [match_any_evidence(ev, frags, refs, doc_id_map=doc_id_map) for ev in evidence_items]
