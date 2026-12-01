"""Admin: live smoke bench reports from bench/reports."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from ragger.api.errors import api_error
from ragger.auth.session import require_admin_session
from ragger.bench_smoke_reports import load_smoke_reports
from ragger.bench_smoke_run import SmokeRunError, run_smoke_1pct
from ragger.config import Settings

router = APIRouter(
    prefix="/v1/admin/quality",
    tags=["admin"],
    dependencies=[Depends(require_admin_session)],
)


def _settings(request: Request) -> Settings:
    settings: Settings | None = getattr(request.app.state, "settings", None)
    assert settings is not None
    return settings


class SmokeReportList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[dict[str, Any]]


@router.get("/smoke-reports", response_model=SmokeReportList)
def list_smoke_reports(request: Request) -> SmokeReportList:
    settings = _settings(request)
    items = load_smoke_reports(settings.resolved_bench_reports_dir())
    return SmokeReportList(items=items)


class SmokeRunOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    report: dict[str, Any]


@router.post("/smoke-run", response_model=SmokeRunOut)
def smoke_run(request: Request) -> SmokeRunOut:
    settings = _settings(request)
    try:
        report = run_smoke_1pct(settings)
    except SmokeRunError as exc:
        raise api_error(502, "smoke_run_failed", detail=str(exc)) from None
    run_id = report.get("run_id")
    if not isinstance(run_id, str):
        raise api_error(502, "smoke_run_failed", detail="raport bez run_id") from None
    return SmokeRunOut(run_id=run_id, report=report)
