import asyncio
import hashlib
import json
import sqlite3
from pathlib import Path
from uuid import UUID

import pytest
from fakes import FakeChunkIndexer
from pydantic import ValidationError

from ragger.contracts.chunks import Chunk
from ragger.contracts.index import IndexingError
from ragger.contracts.ingest import JobStatus, SecurityLog

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "backend/src/ragger/contracts"


def chunk(**changes):
    data = dict(
        chunk_id=UUID(int=1),
        doc_id=UUID(int=2),
        title="PDF",
        page=1,
        page_end=None,
        section=None,
        path="PDF",
        kind="text",
        text="abc",
        content_hash=hashlib.sha256(b"abc").hexdigest(),
        owner_id="local",
        group_ids=(),
    )
    data.update(changes)
    return Chunk(**data)


@pytest.mark.parametrize(
    "changes",
    [
        dict(page=0),
        dict(page_end=0),
        dict(path="wrong"),
        dict(content_hash="0" * 64),
        dict(owner_id=" "),
        dict(group_ids=("g", "g")),
        dict(group_ids=("",)),
        dict(section=""),
        dict(extra="secret"),
    ],
)
def test_invalid_chunk_rejected(changes):
    with pytest.raises(ValidationError):
        chunk(**changes)


def test_chunk_json_roundtrip():
    value = chunk(kind="table", section="Fees", path="PDF › Fees", page_end=2)
    assert Chunk.model_validate_json(value.model_dump_json()) == value
    assert json.loads(value.model_dump_json())["group_ids"] == []


def test_fake_retry_and_failure():
    async def scenario():
        fake = FakeChunkIndexer()
        await fake.index_chunks([chunk()])
        await fake.index_chunks([chunk()])
        assert list(fake.chunks) == [UUID(int=1)]
        with pytest.raises(ValueError):
            await fake.index_chunks([chunk(), chunk()])
        fake.fail = True
        await fake.index_chunks([])
        with pytest.raises(IndexingError, match="index_unavailable"):
            await fake.index_chunks([chunk(chunk_id=UUID(int=3))])
        assert UUID(int=3) not in fake.chunks

    asyncio.run(scenario())


def test_sqlite_rejects_orphan_and_inconsistent_status():
    db = sqlite3.connect(":memory:")
    db.executescript((CONTRACTS / "schema.sql").read_text())
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO ingest_jobs VALUES ('j','b','missing','queued',0,NULL,'t','t')"
        )
    db.execute(
        "INSERT INTO documents VALUES ('d','a.pdf','A',?,'local','[]','a.pdf','t','t')",
        ("a" * 64,),
    )
    db.execute("INSERT INTO ingest_jobs VALUES ('j','b','d','queued',0,NULL,'t','t')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE ingest_jobs SET status='failed'")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM documents")
    db.execute("UPDATE ingest_jobs SET status='failed',error_code='parse_failed'")
    assert db.execute("SELECT status FROM ingest_jobs").fetchone() == ("failed",)


def test_qdrant_named_vectors_and_acl_indexes():
    config = json.loads((CONTRACTS / "qdrant.json").read_text())
    assert config["vectors"] == {"dense": {"size": 1024, "distance": "Cosine"}}
    assert config["sparse_vectors"] == {"sparse": {"modifier": "idf"}}
    assert config["payload_indexes"]["owner_id"] == "keyword"
    assert config["payload_indexes"]["group_ids"] == "keyword"


def test_job_failure_and_security_allowlist():
    data = dict(
        job_id=UUID(int=1),
        batch_id=UUID(int=2),
        doc_id=UUID(int=3),
        status="failed",
        chunks_count=0,
        error_code=None,
        created_at="2026-11-29T00:00:00Z",
        updated_at="2026-11-29T00:00:00Z",
    )
    with pytest.raises(ValidationError):
        JobStatus(**data)
    data["error_code"] = "parse_failed"
    assert JobStatus(**data).status == "failed"
    with pytest.raises(ValidationError):
        SecurityLog(
            event="forbidden_group",
            principal_kind="local",
            principal_id="local",
            requested_group_id="g",
            trace_id="t",
            query="private",
        )


def test_openapi_models_references_and_upload():
    import yaml

    from ragger.contracts.ingest import (
        Document,
        IngestJobTrace,
        IngestStepMetrics,
        IngestStepRecord,
    )

    search = yaml.safe_load((ROOT / "docs/api/search.openapi.yaml").read_text())
    ingest = yaml.safe_load((ROOT / "docs/api/ingest.openapi.yaml").read_text())
    schemas = search["components"]["schemas"]
    ingest_ref = "#/components/schemas/{model}"

    def _strip_defs(node):
        if isinstance(node, dict):
            return {k: _strip_defs(v) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [_strip_defs(child) for child in node]
        return node

    for model in (Chunk, SecurityLog, Document):
        assert schemas[model.__name__] == model.model_json_schema()
    for model in (
        IngestStepMetrics,
        IngestStepRecord,
        IngestJobTrace,
        JobStatus,
    ):
        expected = model.model_json_schema(ref_template=ingest_ref)
        assert _strip_defs(schemas[model.__name__]) == _strip_defs(expected)

    def resolve(value, current):
        if isinstance(value, dict):
            if "$ref" in value:
                file, pointer = value["$ref"].split("#")
                target = search if file == "search.openapi.yaml" else current
                for part in pointer.lstrip("/").split("/"):
                    target = target[part]
                assert target
            for child in value.values():
                resolve(child, current)
        elif isinstance(value, list):
            for child in value:
                resolve(child, current)

    resolve(search, search)
    resolve(ingest, ingest)
    upload = ingest["paths"]["/v1/documents"]["post"]
    schema = upload["responses"]["202"]["content"]["application/json"]["schema"]
    queued, rejected, unchanged = schema["properties"]["items"]["items"]["oneOf"]
    assert queued["properties"]["status"] == {"const": "queued"}
    assert set(queued["required"]) == {"filename", "status", "doc_id", "job_id"}
    assert rejected["properties"]["status"] == {"const": "rejected"}
    assert set(rejected["required"]) == {"filename", "status", "error"}
    assert unchanged["properties"]["status"] == {"const": "unchanged"}
    assert set(unchanged["required"]) == {"filename", "status", "doc_id"}
    assert schemas["Stages"]["required"] == ["bm25", "knn", "rrf"]
    assert schemas["StagePos"]["required"] == ["rank", "score"]
    assert "403" in search["paths"]["/v1/search"]["post"]["responses"]


def test_document_rejects_path_and_non_string_acl():
    from ragger.contracts.ingest import Document

    data = dict(
        doc_id=UUID(int=1),
        filename="a.pdf",
        title="A",
        content_hash="a" * 64,
        owner_id="local",
        group_ids=[],
        storage_key="a.pdf",
        created_at="2026-11-29T00:00:00Z",
        updated_at="2026-11-29T00:00:00Z",
    )
    assert Document(**data).owner_id == "local"
    for changes in (
        {"filename": "../a.pdf"},
        {"storage_key": "/tmp/a.pdf"},
        {"group_ids": [1]},
        {"created_at": "2026-11-29T00:00:00"},
    ):
        with pytest.raises(ValidationError):
            Document(**(data | changes))


def test_sse_examples_are_complete_frames():
    import yaml

    for file, path, method, expected in (
        ("search", "/v1/search", "post", ["stage", "stage", "result"]),
        ("ingest", "/v1/jobs/{job_id}/events", "get", ["status"]),
    ):
        spec = yaml.safe_load((ROOT / f"docs/api/{file}.openapi.yaml").read_text())
        example = spec["paths"][path][method]["responses"]["200"]["content"][
            "text/event-stream"
        ]["example"]
        assert example.endswith("\n\n")
        frames = example.rstrip("\n").split("\n\n")
        events = []
        for frame in frames:
            event, data = frame.split("\n")
            events.append(event.removeprefix("event: "))
            payload = json.loads(data.removeprefix("data: "))
            if events[-1] == "status":
                assert JobStatus.model_validate(payload).status == "completed"
            elif events[-1] == "stage":
                assert payload["stage"] in ("bm25_knn", "rrf", "gemini_decisions")
                assert payload["elapsed_ms"] >= 0
            else:
                assert payload["results"] == [] and payload["abstain"]
        assert events == expected
