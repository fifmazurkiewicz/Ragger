"""Golden case, corpus manifest and review candidate models (quality-vision §2, D-106)."""

from __future__ import annotations

import datetime as dt
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

SLUG = r"^[a-z0-9]+(?:[-_.][a-z0-9]+)*$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DocType(StrEnum):
    TOIP = "toip"  # taryfa / tabela opłat i prowizji
    FID = "fid"  # dokument dotyczący opłat (ustandaryzowany)
    RATES = "oprocentowanie"  # tabele oprocentowania
    REGULATION = "regulamin"
    TERMS = "warunki"  # OWU, warunki szczegółowe
    GUIDE = "instrukcja"
    PRODUCT = "produkt"  # karta produktu, inne materiały produktowe


class ManifestEntry(Strict):
    id: str = Field(pattern=SLUG, description="Identyfikator dokumentu, np. ing-toip-2026-11")
    file: str = Field(
        min_length=1, description="Ścieżka PDF względem bench/corpus/, np. pdf/ing-toip.pdf"
    )
    title: str = ""
    url: str = Field(pattern=r"^https://")
    bank: str = Field(pattern=SLUG)
    type: DocType
    version_date: dt.date | None = None  # None: data obowiązywania niewykryta
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pages: int = Field(gt=0)


class Manifest(Strict):
    documents: list[ManifestEntry]

    @model_validator(mode="after")
    def _unique(self) -> Self:
        for attr in ("id", "file"):
            values = [getattr(d, attr) for d in self.documents]
            dupes = sorted({v for v in values if values.count(v) > 1})
            if dupes:
                raise ValueError(f"zduplikowane {attr} w manifeście: {', '.join(dupes)}")
        return self

    def by_ref(self) -> dict[str, ManifestEntry]:
        """Documents addressable by id or by file name."""
        refs: dict[str, ManifestEntry] = {}
        for d in self.documents:
            refs[d.id] = d
            refs[d.file] = d
        return refs


class QueryClass(StrEnum):
    """Router label (quality-vision §6)."""

    RETRIEVE = "retrieve"
    DECOMPOSE = "decompose"
    CLARIFY = "clarify"
    REFUSE = "refuse"


class Kind(StrEnum):
    """What the question exercises (D-106)."""

    TABLE_LOOKUP = "table_lookup"
    PROSE = "prose"
    COMPARISON = "comparison"
    COLLOQUIAL = "colloquial"
    MULTI_HOP = "multi_hop"
    ABSTAIN = "abstain"


class ChunkRef(Strict):
    """Indexed chunk that holds the quote; chunk_id changes on every re-upload."""

    chunk_id: str = Field(min_length=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class Evidence(Strict):
    doc: str = Field(min_length=1)
    page: int = Field(gt=0)
    quote: str = Field(min_length=8, max_length=400)
    # Informational: matching stays on doc + page + quote, so it survives a new chunker.
    chunks: list[ChunkRef] = Field(default_factory=list, exclude_if=lambda v: not v)


class GoldenCase(Strict):
    id: str = Field(pattern=SLUG)
    query: str = Field(min_length=5, max_length=500)
    groups: list[str] = Field(default_factory=lambda: ["banki-toip"])
    query_class: QueryClass = QueryClass.RETRIEVE
    kind: Kind
    expected_evidence: list[Evidence] = Field(default_factory=list)
    expected_facts: list[str] = Field(default_factory=list)
    reference_answer: str = ""
    must_abstain: bool = False
    tags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.must_abstain != (self.kind is Kind.ABSTAIN):
            raise ValueError("must_abstain: true wymaga kind: abstain (i odwrotnie)")
        if self.must_abstain:
            if self.expected_evidence or self.expected_facts:
                raise ValueError("case must_abstain nie może mieć expected_evidence/expected_facts")
            return self
        if not self.expected_evidence:
            raise ValueError("brak expected_evidence")
        if not [f for f in self.expected_facts if f.strip()]:
            raise ValueError("brak expected_facts")
        if not self.reference_answer:
            raise ValueError("brak reference_answer")
        if self.kind is Kind.MULTI_HOP and len(self.expected_evidence) < 2:
            raise ValueError("multi_hop wymaga co najmniej 2 dowodów")
        return self


ReviewStatus = Literal["pending", "accepted", "rejected"]


class Review(Strict):
    status: ReviewStatus = "pending"
    note: str = ""
    reviewed_at: dt.datetime | None = None


class Origin(Strict):
    model: str
    prompt_version: str
    source_pages: list[str] = Field(default_factory=list)  # "<doc>#<page>"
    generated_at: dt.datetime


class Candidate(Strict):
    case: GoldenCase
    review: Review = Field(default_factory=Review)
    origin: Origin | None = None
