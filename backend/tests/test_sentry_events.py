"""OPS-01: outgoing Sentry events carry no content or secrets (D-42, QA-24 helper).

A capturing transport replaces the network: zero real sends.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
import sentry_sdk
from fastapi.testclient import TestClient
from secret_leak import SECRETS, assert_no_leak, set_secret_env
from sentry_sdk.transport import Transport

from ragger import monitoring
from ragger.config import Settings
from ragger.contracts.index import IndexingError
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app
from ragger.monitoring import (
    capture_provider_unavailable,
    init_monitoring,
    shutdown_monitoring,
)

PDF = b"%PDF-1.4\n% fake minimal\n"
QUERY = "Jaki jest PESEL Jana Kowalskiego 85010112345?"
CONTENT = "SYNTHETIC-DOC-CONTENT poufna treść umowy"
PATH_MARK = "/Users/synthuser/private-docs"
HEADER = "Bearer synth-auth-header-zz9y8x7w6v5u"
FORBIDDEN = (QUERY, CONTENT, PATH_MARK, HEADER, "synthuser", "PESEL")


class CaptureTransport(Transport):
    def __init__(self, options: dict | None = None) -> None:
        super().__init__(options)
        self.events: list[dict] = []

    def capture_envelope(self, envelope) -> None:  # noqa: ANN001
        for item in envelope.items:
            if item.headers.get("type") == "event":
                self.events.append(item.payload.json)

    def text(self) -> str:
        return json.dumps(self.events, default=str)


@pytest.fixture()
def sink(monkeypatch: pytest.MonkeyPatch):
    set_secret_env(monkeypatch)
    transport = CaptureTransport()
    monkeypatch.setattr(monitoring, "_transport", transport)
    assert init_monitoring(Settings())
    yield transport
    shutdown_monitoring()
    sentry_sdk.get_global_scope().set_client(None)


def _assert_clean(sink: CaptureTransport) -> None:
    text = sink.text()
    assert_no_leak(text, "Sentry event")
    for needle in FORBIDDEN:
        assert needle not in text, f"{needle!r} leaked into Sentry event"


def test_disabled_without_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    transport = CaptureTransport()
    monkeypatch.setattr(monitoring, "_transport", transport)
    capture_provider_unavailable("qdrant", code="index_unavailable")
    assert transport.events == []


def test_unexpected_api_error_event_has_no_content(sink, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    app = create_app()

    @app.get("/boom")
    def boom() -> None:
        secret_local = HEADER  # noqa: F841  (must not reach Sentry as a local var)
        raise RuntimeError(
            f"{QUERY} {CONTENT} {PATH_MARK} {SECRETS['OPENROUTER_API_KEY']}"
        )

    with TestClient(app, raise_server_exceptions=False) as client:
        r = client.get(f"/boom?q={QUERY}", headers={"Authorization": HEADER})
        assert r.status_code == 500
        assert r.json() == {"error": "internal_error"}
    assert sink.events, "unexpected error was not reported"
    _assert_clean(sink)
    event = sink.events[0]
    assert event["exception"]["values"][0]["type"] == "RuntimeError"
    assert "value" not in event["exception"]["values"][0]
    for key in ("request", "user", "breadcrumbs", "extra", "server_name", "modules"):
        assert key not in event


def test_provider_unavailable_is_technical_only(sink) -> None:
    capture_provider_unavailable("openrouter", code="embedding_unavailable")
    capture_provider_unavailable("qdrant", code="index_unavailable")
    tags = [e["tags"] for e in sink.events]
    assert {
        "component": "provider",
        "provider": "openrouter",
        "error_code": "embedding_unavailable",
    } in tags
    assert any(t.get("provider") == "qdrant" for t in tags)
    _assert_clean(sink)


def test_release_and_environment_come_from_settings(monkeypatch) -> None:
    monkeypatch.setenv("SENTRY_DSN", SECRETS["SENTRY_DSN"])
    monkeypatch.setenv("SENTRY_ENVIRONMENT", "staging")
    monkeypatch.setenv("SENTRY_RELEASE", "ragger@1.2.3")
    transport = CaptureTransport()
    monkeypatch.setattr(monitoring, "_transport", transport)
    assert init_monitoring(Settings())
    capture_provider_unavailable("qdrant", code="index_unavailable")
    shutdown_monitoring()
    sentry_sdk.get_global_scope().set_client(None)
    assert transport.events[0]["environment"] == "staging"
    assert transport.events[0]["release"] == "ragger@1.2.3"


def _wait_done(client: TestClient, job_id: str) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get(f"/v1/jobs/{job_id}").json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def _run_job(tmp_path: Path, monkeypatch, *, ingest, indexer_error=None) -> dict:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    app = create_app()
    with TestClient(app, raise_server_exceptions=False) as client:
        state = client.app.state.ragger
        state.worker._ingest = ingest
        if indexer_error:

            async def fail(_chunks) -> None:  # noqa: ANN001
                raise indexer_error

            state.indexer.index_chunks = fail  # type: ignore[method-assign]
        r = client.post(
            "/v1/documents", files=[("files[]", ("a.pdf", PDF, "application/pdf"))]
        )
        return _wait_done(client, r.json()["items"][0]["job_id"])


def _ok(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
    return IngestPdfResult(markdown=f"# T\n\n{CONTENT}", pages={1: CONTENT}, tables=())


def _bad(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
    raise ValueError(f"{CONTENT} {PATH_MARK}/a.pdf {SECRETS['LANGFUSE_SECRET_KEY']}")


def test_job_events_have_no_content(tmp_path, monkeypatch) -> None:
    """Terminal job errors (parse + provider outage) reported without content."""
    transport = CaptureTransport()
    monkeypatch.setattr(monitoring, "_transport", transport)
    set_secret_env(monkeypatch)

    parse = _run_job(tmp_path / "a", monkeypatch, ingest=_bad)
    assert parse["status"] == "failed"
    assert any(e["tags"].get("error_code") == "parse_failed" for e in transport.events)

    outage = _run_job(
        tmp_path / "b",
        monkeypatch,
        ingest=_ok,
        indexer_error=IndexingError("index_unavailable"),
    )
    assert outage["status"] == "failed"
    assert any(e["tags"].get("provider") == "qdrant" for e in transport.events)
    _assert_clean(transport)
