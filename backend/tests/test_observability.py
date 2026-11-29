"""QA-01: Langfuse tracing. Expected behavior from D-31/D-35/D-76,
docs/quality-vision.md section 5 and AGENTS.md (disabled without keys, failures never
break work, no ingest content or secrets in events; D-120 allows query content).
No test sends anything: sinks are fakes
and sockets are blocked."""

from __future__ import annotations

import base64
import json
import logging
import socket
import threading
import time
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from ragger.config import Settings
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app
from ragger.observability import (
    Candidate,
    EmbeddingUsage,
    LangfuseHttpSink,
    Stage,
    Tracer,
    build_tracer,
)

MINIMAL_PDF = b"%PDF-1.4\n% fake minimal\n"
PUBLIC = "pk-lf-QA24synth-public"
SECRET = "sk-lf-QA24synth-secret"


@pytest.fixture(autouse=True)
def network_blocked(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    attempts: list[Any] = []

    def refuse(self: socket.socket, address: Any) -> None:
        attempts.append(address)
        raise OSError("network blocked in tests")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    return attempts


class FakeSink:
    def __init__(self, fail: bool = False) -> None:
        self.events: list[dict[str, Any]] = []
        self.fail = fail
        self.closed = False

    def emit(self, event: dict[str, Any]) -> None:
        if self.fail:
            raise RuntimeError("langfuse exploded")
        self.events.append(event)

    def flush(self, timeout: float = 5.0) -> None:
        if self.fail:
            raise RuntimeError("flush exploded")

    def close(self) -> None:
        self.closed = True

    def of(self, kind: str, name: str | None = None) -> list[dict[str, Any]]:
        return [
            e["body"]
            for e in self.events
            if e["type"] == kind and (name is None or e["body"].get("name") == name)
        ]


# --- disabled without keys ------------------------------------------------------


def test_tracer_disabled_without_langfuse_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ragger.observability.langfuse_client as lc

    def boom(*a: Any, **k: Any) -> None:
        raise AssertionError("client must not be created without keys")

    monkeypatch.setattr(lc, "LangfuseHttpSink", boom)
    for public, secret in (("", ""), (PUBLIC, ""), ("", SECRET)):
        tracer = build_tracer(
            Settings(langfuse_public_key=public, langfuse_secret_key=secret)  # type: ignore[arg-type]
        )
        assert tracer.enabled is False
        with tracer.trace("t").span("s") as span:  # all no-ops, no error
            span.set(x=1)
        tracer.flush()
        tracer.close()


def test_tracer_enabled_with_both_keys_uses_configured_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ragger.observability.langfuse_client as lc

    seen: dict[str, Any] = {}

    class Stub(FakeSink):
        def __init__(self, public: str, secret: str, base_url: str) -> None:
            super().__init__()
            seen.update(public=public, secret=secret, base_url=base_url)

    monkeypatch.setattr(lc, "LangfuseHttpSink", Stub)
    tracer = build_tracer(
        Settings(
            langfuse_public_key=PUBLIC,  # type: ignore[arg-type]
            langfuse_secret_key=SECRET,  # type: ignore[arg-type]
            langfuse_base_url="https://eu.cloud.langfuse.com",  # type: ignore[arg-type]
        )
    )
    assert tracer.enabled
    assert seen["base_url"].startswith("https://eu.cloud.langfuse.com")
    assert seen["public"] == PUBLIC and seen["secret"] == SECRET


# --- search-stage interface (IDX-07, wired by codex) ------------------------------


def test_search_trace_records_stage_spans_with_candidates() -> None:
    sink = FakeSink()
    trace = Tracer(sink).trace("search", trace_id="abc123", groups=["g1"])
    assert trace.trace_id == "abc123"  # returned to the API client
    with trace.stage(Stage.RRF, k=60) as span:
        span.candidates(
            [Candidate("c1", 1, score=0.9), Candidate("c2", 2, score=0.5, p=0.8)]
        )
    spans = sink.of("span-create")
    assert [s["name"] for s in spans] == ["rrf"]
    assert spans[0]["traceId"] == "abc123"
    assert spans[0]["output"]["count"] == 2
    assert spans[0]["output"]["candidates"][1] == {
        "chunk_id": "c2",
        "rank": 2,
        "score": 0.5,
        "p": 0.8,
    }
    assert spans[0]["metadata"]["k"] == 60 and spans[0]["metadata"]["duration_ms"] >= 0
    assert {s.value for s in Stage} >= {"bm25", "knn", "rrf", "drex_max"}


def test_search_stage_error_is_recorded_and_not_swallowed() -> None:
    sink = FakeSink()
    trace = Tracer(sink).trace("search")
    with pytest.raises(ValueError):
        with trace.stage(Stage.DREX):
            raise ValueError("user question text must not be logged")
    span = sink.of("span-create")[0]
    assert span["level"] == "ERROR" and span["metadata"]["error"] == "ValueError"
    assert "user question" not in json.dumps(sink.events)


def test_candidate_list_is_capped() -> None:
    sink = FakeSink()
    with Tracer(sink).trace("search").stage(Stage.BM25) as span:
        span.candidates([Candidate(f"c{i}", i) for i in range(500)])
    out = sink.of("span-create")[0]["output"]
    assert out["count"] == 500 and len(out["candidates"]) == 100


def test_broken_sink_never_raises_into_caller() -> None:
    tracer = Tracer(FakeSink(fail=True))
    trace = tracer.trace("search")
    with trace.stage(Stage.KNN) as span:
        span.candidates([Candidate("c", 1)])
    trace.embedding(EmbeddingUsage("m", 5, 0.01))
    trace.end(status="ok")
    tracer.flush()
    tracer.close()


# --- ingest job trace --------------------------------------------------------------


class UsageIndexer:
    """Fake indexer exposing embedding usage like a real embedding-backed one."""

    def __init__(self) -> None:
        self.chunks: dict[Any, Any] = {}
        self.last_embedding_usage: EmbeddingUsage | None = None

    async def index_chunks(self, chunks: Any) -> None:
        for chunk in chunks:
            self.chunks[chunk.chunk_id] = chunk
        self.last_embedding_usage = EmbeddingUsage(
            "text-embedding-3-small", tokens=1234, cost_usd=0.0002
        )


def _client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sink: FakeSink,
    ingest: Any = None,
):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    def stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Stub title\n\nParagraph on page one.",
            pages={1: "Paragraph on page one."},
            tables=(),
        )

    app = create_app()
    with TestClient(app) as client:
        state = client.app.state.ragger
        state.worker._ingest = ingest or stub_ingest
        state.tracer = state.worker._tracer = Tracer(sink)
        state.worker._indexer = UsageIndexer()
        yield client


def _upload_and_wait(client: TestClient) -> dict[str, Any]:
    resp = client.post(
        "/v1/documents",
        files=[("files[]", ("confidential-name.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    job_id = UUID(resp.json()["items"][0]["job_id"])
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get(f"/v1/jobs/{job_id}").json()
        if body["status"] in ("completed", "failed"):
            time.sleep(0.05)  # the worker finishes the trace right after the status
            return body
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_ingest_job_trace_has_stages_counts_timings_and_embedding_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sink = FakeSink()
    for client in _client(tmp_path, monkeypatch, sink):
        job = _upload_and_wait(client)
        assert job["status"] == "completed"
    spans = {s["name"]: s for s in sink.of("span-create")}
    assert set(spans) == {"parsing", "chunking", "indexing"}
    assert spans["parsing"]["metadata"]["pages"] == 1
    assert spans["chunking"]["metadata"]["chunks"] == job["chunks_count"] >= 1
    assert all(s["metadata"]["duration_ms"] >= 0 for s in spans.values())
    gen = sink.of("generation-create")[0]
    assert gen["model"] == "text-embedding-3-small"
    assert gen["usageDetails"] == {"input": 1234}
    assert gen["costDetails"] == {"total": 0.0002}
    final = sink.of("trace-create", "ingest.job")[-1]
    assert final["output"] == {
        "status": "completed",
        "error_code": None,
        "chunks_count": job["chunks_count"],
    }
    assert final["metadata"]["job_id"] and final["metadata"]["doc_id"]
    assert {s["traceId"] for s in spans.values()} == {final["id"]}


def test_ingest_trace_carries_no_file_names_paths_or_error_messages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sink = FakeSink()

    def failing(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        raise ValueError(f"cannot read {pdf} salary table")

    for client in _client(tmp_path, monkeypatch, sink, ingest=failing):
        job = _upload_and_wait(client)
        assert job["status"] == "failed" and job["error_code"] == "parse_failed"
    dump = json.dumps(sink.events)
    for forbidden in ("confidential-name", str(tmp_path), "salary", "cannot read"):
        assert forbidden not in dump
    parsing = sink.of("span-create", "parsing")[0]
    assert parsing["level"] == "ERROR" and parsing["metadata"]["error"] == "ValueError"
    assert sink.of("trace-create", "ingest.job")[-1]["output"]["error_code"] == (
        "parse_failed"
    )


def test_ingest_succeeds_when_langfuse_sink_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for client in _client(tmp_path, monkeypatch, FakeSink(fail=True)):
        assert _upload_and_wait(client)["status"] == "completed"


def test_app_shutdown_closes_the_tracer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sink = FakeSink()
    for client in _client(tmp_path, monkeypatch, sink):
        assert client.app.state.ragger.tracer.enabled
    assert sink.closed is True


# --- HTTP sink (Langfuse ingestion API), network blocked ---------------------


def _sink(**kw: Any) -> tuple[LangfuseHttpSink, list[tuple[str, dict[str, str], dict]]]:
    calls: list[tuple[str, dict[str, str], dict]] = []

    def post(url: str, headers: dict[str, str], body: bytes, timeout: float) -> None:
        calls.append((url, headers, json.loads(body)))

    return LangfuseHttpSink(
        PUBLIC, SECRET, "https://cloud.langfuse.com/", post=post, **kw
    ), calls


def test_http_sink_batches_events_to_ingestion_endpoint_with_basic_auth() -> None:
    sink, calls = _sink()
    tracer = Tracer(sink)
    tracer.trace("search").end(ok=True)
    tracer.flush()
    tracer.close()
    url, headers, body = calls[0]
    assert url == "https://cloud.langfuse.com/api/public/ingestion"
    assert (
        headers["Authorization"]
        == "Basic " + base64.b64encode(f"{PUBLIC}:{SECRET}".encode()).decode()
    )
    assert [e["type"] for e in body["batch"]] == ["trace-create", "trace-create"]
    assert all(e["id"] and e["timestamp"] for e in body["batch"])


def test_http_sink_survives_failing_post_and_blocked_network(
    network_blocked: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    sink = LangfuseHttpSink(PUBLIC, SECRET, "https://cloud.langfuse.com")  # real post
    tracer = Tracer(sink)
    with caplog.at_level(logging.DEBUG):
        tracer.trace("t").end()
        tracer.flush()
        tracer.close()
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "langfuse_send_failed" in text
    assert PUBLIC not in text and SECRET not in text  # no credentials in logs
    assert base64.b64encode(f"{PUBLIC}:{SECRET}".encode()).decode() not in text


def test_http_sink_never_blocks_when_queue_is_full() -> None:
    gate = threading.Event()

    def slow_post(*args: Any) -> None:
        gate.wait(5)

    sink = LangfuseHttpSink(
        PUBLIC, SECRET, "https://x.example", post=slow_post, max_queue=3, batch_size=1
    )
    start = time.monotonic()
    for i in range(50):
        sink.emit({"id": str(i), "type": "trace-create", "timestamp": "t", "body": {}})
    assert time.monotonic() - start < 1.0
    assert sink.dropped > 0
    gate.set()
    sink.close()
