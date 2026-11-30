"""RT-03: live router probe against fake /v1/search."""

from __future__ import annotations

from pathlib import Path

from ragger_bench.fake_api import stack_from_corpus
from ragger_bench.router_probe import load_probe_set, run_router_probe, write_probe_report

from .conftest import Corpus

SMOKE = Path(__file__).resolve().parents[1] / "golden" / "golden-router-smoke.yaml"


def test_router_probe_against_fake_backend(corpus: Corpus) -> None:
    golden_path = corpus.paths.root / "golden" / "golden-router-smoke.yaml"
    golden_path.parent.mkdir(parents=True, exist_ok=True)
    golden_path.write_text(SMOKE.read_text(encoding="utf-8"))
    version, cases = load_probe_set(golden_path)
    assert version == "golden-router-smoke"
    assert len(cases) == 3
    stack = stack_from_corpus(corpus.docs, corpus.pages, [])
    url = stack.start()
    try:
        report = run_router_probe(
            corpus.paths,
            backend_url=url,
            golden_path=golden_path,
        )
    finally:
        stack.close()
    assert report.metrics["accuracy"] == 1.0
    assert report.metrics["correct"] == 3
    md, js = write_probe_report(report, corpus.paths.reports_dir)
    assert js.is_file() and md.is_file()
    assert "router-probe-" in js.name
