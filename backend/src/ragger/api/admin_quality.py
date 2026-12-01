"""Admin: live smoke bench reports from bench/reports."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from ragger.auth.session import require_admin_session
from ragger.bench_smoke_reports import load_smoke_reports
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
