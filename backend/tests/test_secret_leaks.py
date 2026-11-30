"""QA-24: no key reaches logs, API responses or SSE events (D-116)."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from secret_leak import (
    SECRETS,
    assert_no_leak,
    capture_all_logs,
    find_leaks,
    logs_text,
    set_secret_env,
)

from ragger.config import Settings
from ragger.contracts.index import IndexingError
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app

PDF = b"%PDF-1.4\n% fake minimal\n"
LEAKY = " ".join(SECRETS.values())


def _ok(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
    return IngestPdfResult(
        markdown="# T\n\nBody text.", pages={1: "Body text."}, tables=()
    )


def _boom(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
    raise RuntimeError(f"provider rejected credentials: {LEAKY}")


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    set_secret_env(monkeypatch)
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(client)
        yield client, client.app.state.ragger


def _wait(client: TestClient, job_id: str) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get(f"/v1/jobs/{job_id}").json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def _upload(client: TestClient, name: str = "a.pdf") -> dict:
    r = client.post(
        "/v1/documents", files=[("files[]", (name, PDF, "application/pdf"))]
    )
    assert r.status_code == 202
    return r.json()["items"][0]


def test_synthetic_secrets_are_really_loaded(env) -> None:
    # guards the guard: otherwise every "no leak" assertion below would be vacuous
    _client, state = env
    assert (
        state.settings.openrouter_api_key.get_secret_value()
        == SECRETS["OPENROUTER_API_KEY"]
    )
    assert state.settings.sentry_dsn.get_secret_value() == SECRETS["SENTRY_DSN"]
    assert find_leaks(f"x {SECRETS['LANGFUSE_SECRET_KEY'][5:20]} y")


def test_settings_repr_and_dump_hide_secrets(env) -> None:
    _client, state = env
    s: Settings = state.settings
    assert_no_leak(
        repr(s) + str(s) + str(s.model_dump()) + s.model_dump_json(), "Settings"
    )


def test_failed_ingest_with_secret_in_exception_stays_out_of_job_logs_and_stream(
    env, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    client, state = env
    state.worker._ingest = _boom  # type: ignore[method-assign]
    with capture_all_logs(caplog):
        item = _upload(client)
        job = _wait(client, item["job_id"])
        assert job["status"] == "failed"
        stream = client.get(f"/v1/jobs/{item['job_id']}/events").text
    out = capfd.readouterr()
    assert "event: status" in stream
    for where, text in {
        "job status": str(job),
        "SSE stream": stream,
        "logs": logs_text(caplog),
        "stdout/stderr": out.out + out.err,
    }.items():
        assert_no_leak(text, where)


def test_indexing_failure_with_secret_stays_out_of_outputs(
    env, caplog: pytest.LogCaptureFixture
) -> None:
    client, state = env
    state.worker._ingest = _ok  # type: ignore[method-assign]

    async def fail(_chunks: object) -> None:
        raise IndexingError("index_failed", LEAKY)

    state.indexer.index_chunks = fail  # type: ignore[method-assign]
    with capture_all_logs(caplog):
        item = _upload(client)
        job = _wait(client, item["job_id"])
        chunks = client.get(f"/v1/documents/{item['doc_id']}/chunks")
    assert job["status"] == "failed"
    assert_no_leak(str(job) + chunks.text, "API response")
    assert_no_leak(logs_text(caplog), "logs")


def test_sse_error_event_does_not_carry_secret(
    env, caplog: pytest.LogCaptureFixture
) -> None:
    client, state = env
    state.worker._ingest = _ok  # type: ignore[method-assign]
    item = _upload(client)
    _wait(client, item["job_id"])
    real = state.store.get_job
    calls = {"n": 0}

    def flaky(job_id: UUID):
        calls["n"] += 1
        if (
            calls["n"] > 1
        ):  # 1st call: existence check in the route; 2nd: inside the stream
            raise RuntimeError(f"db password {LEAKY}")
        return real(job_id)

    state.store.get_job = flaky  # type: ignore[method-assign]
    with capture_all_logs(caplog):
        stream = client.get(f"/v1/jobs/{item['job_id']}/events").text
    assert "event: error" in stream
    assert_no_leak(stream, "SSE event: error")
    assert_no_leak(logs_text(caplog), "logs")


def test_unhandled_server_error_response_and_logs_hide_secret(
    env, caplog: pytest.LogCaptureFixture
) -> None:
    client, state = env

    def explode(_job_id: UUID):
        raise RuntimeError(f"unexpected {LEAKY}")

    state.store.get_job = explode  # type: ignore[method-assign]
    with capture_all_logs(caplog):
        r = client.get(f"/v1/jobs/{UUID(int=1)}")
    assert r.status_code == 500
    assert_no_leak(r.text + str(dict(r.headers)), "500 response")


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/v1/jobs/not-a-uuid", {}),
        ("get", f"/v1/jobs/{UUID(int=2)}", {}),
        ("get", f"/v1/jobs/{UUID(int=2)}/events", {}),
        ("get", f"/v1/documents/{UUID(int=2)}/chunks", {}),
        ("get", f"/v1/documents/{UUID(int=2)}/chunks?offset=-1", {}),
        ("post", "/v1/documents", {}),
        ("get", "/nope", {}),
        ("get", "/health", {}),
        ("get", "/openapi.json", {}),
    ],
)
def test_error_and_meta_responses_contain_no_secret(env, method, path, kwargs) -> None:
    client, _state = env
    r = getattr(client, method)(path, **kwargs)
    assert_no_leak(r.text + str(dict(r.headers)), f"{method} {path}")


def test_rejected_upload_filename_with_secret_is_not_logged_by_us_unredacted(
    env, caplog: pytest.LogCaptureFixture
) -> None:
    # A storage failure is logged with its traceback; the environment secret must not
    # appear in it.
    client, state = env

    def fail(*_a: object, **_k: object) -> None:
        raise OSError(f"disk error {LEAKY}")

    state.store.queue_document = fail  # type: ignore[method-assign]
    with capture_all_logs(caplog):
        r = client.post(
            "/v1/documents", files=[("files[]", ("a.pdf", PDF, "application/pdf"))]
        )
    assert r.status_code == 202
    assert r.json()["items"][0]["status"] == "rejected"
    assert_no_leak(r.text, "upload response")
    assert_no_leak(logs_text(caplog), "logs")
