"""GET /v1/admin/quality/smoke-reports — live bench/reports JSON."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ragger.main import create_app

SESSION = "quality-smoke-session"


def test_smoke_reports_empty_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RAGGER_BENCH_REPORTS_DIR", str(reports))
    with TestClient(create_app()) as client:
        client.app.state.admin_session_secret = SESSION
        client.cookies.set("ragger_session", SESSION)
        response = client.get("/v1/admin/quality/smoke-reports")
        assert response.status_code == 200
        assert response.json() == {"items": []}


def test_smoke_reports_reads_golden_smoke_1pct(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RAGGER_BENCH_REPORTS_DIR", str(reports))
    payload = {
        "run_id": "20261201T120000Z",
        "golden_version": "golden-smoke-1pct",
        "case_count": 1,
        "evaluated_count": 1,
        "metrics": {"bm25": {"hit@1": 1.0}, "knn": {}, "rrf": {}},
    }
    (reports / "20261201T120000Z.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    (reports / "golden-v1-run.json").write_text(
        json.dumps({"run_id": "x", "golden_version": "golden-v1"}),
        encoding="utf-8",
    )
    with TestClient(create_app()) as client:
        client.app.state.admin_session_secret = SESSION
        client.cookies.set("ragger_session", SESSION)
        response = client.get("/v1/admin/quality/smoke-reports")
        assert response.status_code == 200
        items = response.json()["items"]
        assert len(items) == 1
        assert items[0]["run_id"] == "20261201T120000Z"


def test_smoke_reports_requires_admin_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RAGGER_BENCH_REPORTS_DIR", str(reports))
    with TestClient(create_app()) as client:
        client.app.state.admin_session_secret = SESSION
        assert client.get("/v1/admin/quality/smoke-reports").status_code == 401


def test_smoke_run_returns_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RAGGER_BENCH_REPORTS_DIR", str(reports))
    payload = {
        "run_id": "20261201T130000Z",
        "golden_version": "golden-smoke-1pct",
        "case_count": 1,
        "evaluated_count": 1,
        "metrics": {"bm25": {"hit@1": 1.0}, "knn": {}, "rrf": {}},
    }

    def _fake(_settings):
        return payload

    monkeypatch.setattr("ragger.api.admin_quality.run_smoke_1pct", _fake)
    with TestClient(create_app()) as client:
        client.app.state.admin_session_secret = SESSION
        client.cookies.set("ragger_session", SESSION)
        response = client.post("/v1/admin/quality/smoke-run")
        assert response.status_code == 200
        body = response.json()
        assert body["run_id"] == "20261201T130000Z"
        assert body["report"]["golden_version"] == "golden-smoke-1pct"


def test_smoke_run_requires_admin_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path / "data"))
    with TestClient(create_app()) as client:
        client.app.state.admin_session_secret = SESSION
        assert client.post("/v1/admin/quality/smoke-run").status_code == 401
