"""Frozen benchmark in benchmarks/wzorcowy-bank, chunk refs and the bench auth header."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from ragger_bench.models import Evidence
from ragger_bench.runner import load_golden_cases, resolve_api_headers
from ragger_bench.store import Paths, load_manifest
from ragger_bench.validate import PageCache, validate_file

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "wzorcowy-bank"
GOLDEN = ROOT / "golden" / "golden-wzorcowy-v1.yaml"


def test_golden_set_matches_the_frozen_document() -> None:
    paths = Paths(ROOT)
    manifest = load_manifest(paths.manifest)
    (doc,) = manifest.documents
    pdf = paths.corpus_dir / doc.file
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == doc.sha256

    report = validate_file(GOLDEN, manifest.by_ref(), PageCache(paths.pages_dir))
    assert report.errors == []

    _, cases = load_golden_cases(GOLDEN)
    assert len(cases) == 20
    assert sum(c.must_abstain for c in cases) == 3
    assert sum(c.kind.value == "multi_hop" for c in cases) == 3
    assert sum("pulapka-produktowa" in c.tags for c in cases) == 2
    assert all(ev.chunks for c in cases for ev in c.expected_evidence)


def test_chunk_refs_round_trip_and_stay_out_of_sets_without_them() -> None:
    plain = {"doc": "d", "page": 1, "quote": "dosłowny cytat"}
    assert Evidence.model_validate(plain).model_dump(mode="json") == plain

    mapped = plain | {"chunks": [{"chunk_id": "c1", "content_hash": "a" * 64}]}
    assert Evidence.model_validate(mapped).model_dump(mode="json") == mapped


def test_api_key_is_sent_as_bearer_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BENCH_TEST_KEY", "synthetic-key")
    assert resolve_api_headers("BENCH_TEST_KEY") == {"Authorization": "Bearer synthetic-key"}
