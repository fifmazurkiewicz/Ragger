"""Owner CLI rehearsal with one golden-v1 query on an isolated loopback port."""

import json
from pathlib import Path

from ragger_bench.cli import main
from ragger_bench.fake_api import stack_from_corpus
from ragger_bench.ingest import doc_id_map_path, save_doc_id_map
from ragger_bench.runner import load_golden_cases
from ragger_bench.store import Paths, load_manifest, save_golden, save_pages
from ragger_bench.validate import PageCache


def test_owner_cli_one_case(tmp_path: Path) -> None:
    paths, source = Paths(tmp_path), Paths()
    fixture = json.loads((source.root / "fixtures/gate.json").read_text())
    _, cases = load_golden_cases(source.golden)
    case = next(case for case in cases if case.id == fixture["ids"][0])
    docs = load_manifest(source.manifest).documents
    paths.manifest.parent.mkdir()
    paths.manifest.write_bytes(source.manifest.read_bytes())
    for doc, page, text in fixture["pages"]:
        if doc == case.expected_evidence[0].doc and page == case.expected_evidence[0].page:
            save_pages(paths.pages_dir, doc, {page: text})
    save_golden(paths.golden, [case], version="phase-i-smoke")
    stack = stack_from_corpus(docs, PageCache(paths.pages_dir), [case])
    save_doc_id_map(
        doc_id_map_path(paths.corpus_dir), {v: k for k, v in stack.state.uuid_by_manifest.items()}
    )
    url = stack.start()
    try:
        assert main(["--root", str(tmp_path), "run", "--backend", url, "--skip-ingest"]) == 0
    finally:
        stack.close()
    report = json.loads(next(paths.reports_dir.glob("*.json")).read_text())
    assert report["evaluated_count"] == 1
    assert report["unmapped_doc_ids"] == 0
    assert report["metrics"]["rrf"]["hit@5"] == 1
