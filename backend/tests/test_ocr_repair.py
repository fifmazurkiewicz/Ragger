"""D-144: PDFs with a broken text layer are re-parsed with OCR of broken pages."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from ragger.ingest.chunking import ChunkingReport
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app

PDF = b"%PDF-1.4\n% fake minimal\n"
GOOD = "Opłata za prowadzenie rachunku wynosi dziesięć złotych miesięcznie."
BAD = "\ufffd" * 5 + " " + "\ufffd" * 6 + " " + "\ufffd" * 3


def _result(paragraphs: list[str]) -> IngestPdfResult:
    md = "# Regulamin\n\n## Rozdział\n\n" + "\n\n".join(paragraphs)
    return IngestPdfResult(markdown=md, pages={1: md}, tables=())


class Ingestor:
    """Stub parser: broken text layer unless asked to repair it."""

    def __init__(self, broken: IngestPdfResult, repaired: IngestPdfResult | Exception):
        self.broken, self.repaired = broken, repaired
        self.calls: list[bool] = []

    def __call__(
        self, path: Path, *, ocr: bool = False, repair_broken: bool = False
    ) -> IngestPdfResult:
        self.calls.append(repair_broken)
        if not repair_broken:
            return self.broken
        if isinstance(self.repaired, Exception):
            raise self.repaired
        return self.repaired


@pytest.fixture()
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    def go(ingestor: Ingestor, *, enabled: bool = True, force: bool = False) -> dict:
        monkeypatch.setenv("INGEST_OCR_REPAIR", "true" if enabled else "false")
        from ragger.index.memory import MemoryChunkIndexer

        with TestClient(create_app()) as client:
            from conftest import open_ingest_without_bearer

            open_ingest_without_bearer(client)
            state = client.app.state.ragger
            index = MemoryChunkIndexer()
            state.indexer = index
            state.worker._indexer = index  # type: ignore[attr-defined]
            state.worker._ingest = ingestor  # type: ignore[method-assign]
            if force:  # what reindex_group.py --force-ocr does, per job
                real_enqueue = state.worker.enqueue

                async def forced(job_id: UUID) -> None:
                    await real_enqueue(job_id, force_ocr=True)

                state.worker.enqueue = forced  # type: ignore[method-assign]
            resp = client.post(
                "/v1/documents",
                files=[("files[]", ("r.pdf", PDF, "application/pdf"))],
            )
            job_id = UUID(resp.json()["items"][0]["job_id"])
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                body = client.get(f"/v1/jobs/{job_id}").json()
                if body["status"] in ("completed", "failed"):
                    return body
                time.sleep(0.02)
        raise AssertionError("job did not finish")

    return go


def _warnings(job: dict) -> list[str]:
    return [w for step in job["trace"]["steps"] for w in step["warnings"]]


def test_broken_text_layer_is_reparsed_with_ocr_and_traced(run) -> None:
    ingestor = Ingestor(_result([BAD] * 12 + [GOOD]), _result([GOOD] * 13))
    job = run(ingestor)
    assert ingestor.calls == [False, True]
    assert job["status"] == "completed"
    assert job["chunks_count"] >= 1
    stages = [s["stage"] for s in job["trace"]["steps"]]
    assert stages == ["parsing", "parsing", "chunking", "indexing"]
    used = [w for w in _warnings(job) if w.startswith("ocr_repair_used:")]
    assert used and "garbled_paragraphs=12/13" in used[0]


def test_healthy_document_never_pays_for_ocr(run) -> None:
    ingestor = Ingestor(_result([GOOD] * 5), _result([GOOD]))
    job = run(ingestor)
    assert ingestor.calls == [False]
    assert not [w for w in _warnings(job) if w.startswith("ocr_repair")]


def test_a_few_garbled_paragraphs_do_not_trigger_ocr(run) -> None:
    ingestor = Ingestor(_result([BAD] * 3 + [GOOD] * 30), _result([GOOD]))
    run(ingestor)
    assert ingestor.calls == [False]


def test_ocr_failure_keeps_the_original_chunks(run) -> None:
    ingestor = Ingestor(_result([BAD] * 12 + [GOOD]), RuntimeError("model missing"))
    job = run(ingestor)
    assert job["status"] == "completed"
    assert job["chunks_count"] >= 1
    assert any(w.startswith("ocr_repair_failed:") for w in _warnings(job))


def test_ocr_result_that_is_no_better_is_discarded(run) -> None:
    broken = _result([BAD] * 12 + [GOOD])
    ingestor = Ingestor(broken, broken)
    job = run(ingestor)
    assert any(w.startswith("ocr_repair_discarded:") for w in _warnings(job))


def test_ocr_repair_can_be_switched_off(run) -> None:
    ingestor = Ingestor(_result([BAD] * 12 + [GOOD]), _result([GOOD] * 13))
    run(ingestor, enabled=False)
    assert ingestor.calls == [False]


def test_forced_ocr_runs_below_threshold_and_is_traced(run) -> None:
    ingestor = Ingestor(_result([BAD] * 3 + [GOOD] * 30), _result([GOOD] * 34))
    job = run(ingestor, force=True)
    assert ingestor.calls == [False, True]
    used = [w for w in _warnings(job) if w.startswith("ocr_repair_used:")]
    assert used and used[0].endswith(":forced=1")


def test_forced_ocr_result_that_is_no_better_is_still_discarded(run) -> None:
    same = _result([BAD] * 3 + [GOOD] * 30)
    ingestor = Ingestor(same, same)
    job = run(ingestor, force=True)
    discarded = [w for w in _warnings(job) if w.startswith("ocr_repair_discarded:")]
    assert discarded and discarded[0].endswith(":forced=1")


def test_forced_ocr_failure_keeps_chunks_and_is_marked(run) -> None:
    ingestor = Ingestor(_result([BAD] * 3 + [GOOD] * 30), RuntimeError("x"))
    job = run(ingestor, force=True)
    assert job["status"] == "completed"
    failed = [w for w in _warnings(job) if w.startswith("ocr_repair_failed:")]
    assert failed and failed[0].endswith(":forced=1")


def test_default_enqueue_is_not_forced_and_trace_has_no_marker(run) -> None:
    ingestor = Ingestor(_result([BAD] * 12 + [GOOD]), _result([GOOD] * 13))
    job = run(ingestor)
    assert not any("forced=1" in w for w in _warnings(job))


def test_below_threshold_is_not_repaired_without_force_even_when_enabled(run) -> None:
    ingestor = Ingestor(_result([BAD] * 3 + [GOOD] * 30), _result([GOOD] * 34))
    run(ingestor)
    assert ingestor.calls == [False]


def test_force_overrides_the_global_switch(run) -> None:
    ingestor = Ingestor(_result([BAD] * 3 + [GOOD] * 30), _result([GOOD] * 34))
    run(ingestor, enabled=False, force=True)
    assert ingestor.calls == [False, True]


@pytest.mark.parametrize(
    ("dropped", "kept", "triggers"),
    [
        (236, 87, True),
        (65, 249, True),
        (39, 49, True),
        (9, 1, False),
        (10, 400, False),
        (0, 50, False),
    ],
)
def test_threshold_matches_the_three_pko_documents(dropped, kept, triggers) -> None:
    report = ChunkingReport((), (), dropped, kept)
    assert (report.ocr_repair_reason() is not None) is triggers


def test_quality_report_snapshot_needs_only_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
    import chunk_quality_report as cqr

    monkeypatch.setattr(cqr, "snapshot", lambda: {"chunks": 1})
    out = tmp_path / "before.json"
    assert cqr.main(["snapshot", str(out)]) == 0
    assert json.loads(out.read_text()) == {"chunks": 1}
