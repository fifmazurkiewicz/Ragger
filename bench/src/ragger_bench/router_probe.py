"""RT-03 thin: live ``/v1/search`` probe vs a small labelled set (smoke / regression)."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .models import QueryClass, Strict
from .router_metrics import RouterAggregate, RouterEvalReport, RouterOutcome, aggregate_router
from .runner import git_head_commit, resolve_api_headers
from .search import SearchResponse
from .store import Paths, atomic_write, load_yaml


class ProbeCase(Strict):
    id: str = Field(pattern=r"^[a-z0-9]+(?:[-_.][a-z0-9]+)*$")
    query: str = Field(min_length=1, max_length=500)
    query_class: QueryClass


class ProbeSetFile(BaseModel):
    model_config = ConfigDict(extra="ignore")

    version: str
    cases: list[ProbeCase]


def load_probe_set(path: Path) -> tuple[str, list[ProbeCase]]:
    data = load_yaml(path)
    parsed = ProbeSetFile.model_validate(data)
    return parsed.version, parsed.cases


def _search(client: httpx.Client, query: str) -> SearchResponse:
    resp = client.post("/v1/search", json={"query": query, "top_k": 1})
    if resp.status_code != 200:
        raise RuntimeError(f"search → {resp.status_code}: {resp.text[:200]}")
    return SearchResponse.model_validate(resp.json())


def run_router_probe(
    paths: Paths,
    *,
    backend_url: str,
    golden_path: Path,
    timeout_s: float = 60.0,
    api_key_env: str | None = None,
) -> RouterEvalReport:
    headers = resolve_api_headers(api_key_env)
    version, cases = load_probe_set(golden_path)
    commit = git_head_commit(paths.root.parent)
    run_id = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    outcomes: list[RouterOutcome] = []
    failures: list[dict[str, str]] = []
    timeout = httpx.Timeout(timeout_s)
    with httpx.Client(base_url=backend_url.rstrip("/"), timeout=timeout, headers=headers) as client:
        for case in cases:
            try:
                resp = _search(client, case.query)
            except RuntimeError as exc:
                failures.append({"case_id": case.id, "reason": str(exc)})
                continue
            outcomes.append(
                RouterOutcome(
                    case_id=case.id,
                    expected=case.query_class.value,
                    actual=resp.query_class,
                    match=case.query_class.value == resp.query_class,
                    query_prefix=case.query[:80],
                )
            )
    return RouterEvalReport(
        run_id=run_id,
        golden_version=version,
        git_commit=commit,
        backend_url=backend_url,
        metrics=aggregate_router(outcomes),
        outcomes=outcomes,
        failures=failures,
    )


def write_probe_report(report: RouterEvalReport, reports_dir: Path) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    base = reports_dir / f"router-probe-{report.run_id}"
    json_path = base.with_suffix(".json")
    md_path = base.with_suffix(".md")
    metrics: RouterAggregate = report.metrics
    payload = {
        "run_id": report.run_id,
        "golden_version": report.golden_version,
        "git_commit": report.git_commit,
        "backend_url": report.backend_url,
        "metrics": metrics,
        "mismatches": metrics["mismatches"],
        "failures": report.failures,
    }
    atomic_write(json_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    lines = [
        f"# Router probe `{report.run_id}`",
        "",
        f"- Golden: **{report.golden_version}**",
        f"- Backend: `{report.backend_url}`",
        f"- Trafność: **{metrics['correct']}/{metrics['labeled']}** ({metrics['accuracy']:.1%})",
        "",
    ]
    if metrics["mismatches"]:
        lines.append("## Niedopasowania")
        lines.append("")
        for mismatch in metrics["mismatches"]:
            lines.append(
                f"- `{mismatch['case_id']}`: oczekiwano **{mismatch['expected']}**, "
                f"otrzymano **{mismatch['actual']}**"
            )
        lines.append("")
    atomic_write(md_path, "\n".join(lines))
    return md_path, json_path
