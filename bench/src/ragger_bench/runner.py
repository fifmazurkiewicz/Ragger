"""Golden set benchmark driver (QA-22, QA-06/07)."""

from __future__ import annotations

import datetime as dt
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from .ingest import doc_id_map_path, ingest_manifest_corpus, load_doc_id_map
from .match import DocIdMap
from .metrics import (
    CaseStageMetrics,
    doc_id_map_from_dict,
    evaluate_case_stage,
    failures_for_report,
    summarize_cost,
    summarize_latency,
)
from .models import GoldenCase
from .report import RunReport, write_report
from .search import STAGES_WITH_LIST_METRICS, SearchResponse, StageName
from .store import Paths, load_manifest, load_yaml
from .trail import aggregate_funnel, build_evidence_trails, trail_to_json


@dataclass
class RunConfig:
    backend_url: str = "http://127.0.0.1:8000"
    golden_path: Path | None = None
    skip_ingest: bool = False
    ingest_only: bool = False
    top_k: int = 30
    timeout_s: float = 120.0


@dataclass
class RunOutcome:
    report: RunReport
    md_path: Path
    json_path: Path
    exit_code: int = 0


def git_head_commit(repo_root: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def load_golden_cases(path: Path) -> tuple[str, list[GoldenCase]]:
    data = load_yaml(path)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: oczekiwano mapy golden setu")
    version = str(data.get("version", path.stem))
    raw_cases = data.get("cases") or []
    cases = [GoldenCase.model_validate(c) for c in raw_cases]
    return version, cases


def _search(
    client: httpx.Client,
    case: GoldenCase,
    *,
    top_k: int,
) -> SearchResponse:
    body: dict[str, Any] = {
        "query": case.query,
        "top_k": top_k,
        "include_stages": True,
    }
    if case.groups:
        body["scope"] = {"group_ids": case.groups}
    resp = client.post("/v1/search", json=body)
    if resp.status_code != 200:
        raise RuntimeError(f"search {case.id} → {resp.status_code}: {resp.text[:300]}")
    return SearchResponse.model_validate(resp.json())


def count_unmapped_fragments(responses: list[SearchResponse], mapping: dict[str, str]) -> int:
    known = set(mapping)
    seen: set[str] = set()
    for resp in responses:
        for frag in resp.results:
            if frag.doc_id not in known and frag.doc_id not in seen:
                seen.add(frag.doc_id)
    return len(seen)


def run_benchmark(paths: Paths, config: RunConfig) -> RunOutcome:
    repo_root = paths.root.parent
    commit = git_head_commit(repo_root)
    golden_path = config.golden_path or paths.golden
    version, cases = load_golden_cases(golden_path)
    manifest = load_manifest(paths.manifest)
    refs = manifest.by_ref()
    run_id = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")

    mapping: dict[str, str] = {}
    map_path = doc_id_map_path(paths.corpus_dir)
    if config.skip_ingest:
        mapping = load_doc_id_map(map_path)
        if not mapping:
            raise RuntimeError("brak doc_id_map — uruchom bez --skip-ingest albo wgraj korpus")
    else:
        mapping = ingest_manifest_corpus(
            config.backend_url,
            manifest.documents,
            paths.corpus_dir,
            git_commit=commit,
        )

    if config.ingest_only:
        report = RunReport(
            run_id=run_id,
            golden_version=version,
            git_commit=commit,
            backend_url=config.backend_url,
            config={"ingest_only": True},
            case_count=len(cases),
            evaluated_count=0,
            skipped_abstain=0,
            unmapped_doc_ids=0,
        )
        md, js = write_report(report, paths.reports_dir)
        return RunOutcome(report, md, js, 0)

    doc_map: DocIdMap | None = doc_id_map_from_dict(mapping) if mapping else None
    stage_rows: dict[StageName, list[CaseStageMetrics]] = {s: [] for s in STAGES_WITH_LIST_METRICS}
    failures: list[dict[str, object]] = []
    per_case: list[dict[str, Any]] = []
    responses: list[SearchResponse] = []
    all_trails = []
    skipped_abstain = 0

    timeout = httpx.Timeout(config.timeout_s)
    with httpx.Client(base_url=config.backend_url.rstrip("/"), timeout=timeout) as client:
        for case in cases:
            if case.must_abstain:
                skipped_abstain += 1
                continue
            try:
                resp = _search(client, case, top_k=config.top_k)
            except RuntimeError as exc:
                failures.append(
                    {"case_id": case.id, "query": case.query[:120], "reasons": [str(exc)]}
                )
                continue
            responses.append(resp)
            trails = build_evidence_trails(case, resp, refs, doc_id_map=doc_map)
            all_trails.extend(trails)
            by_stage: dict[StageName, CaseStageMetrics] = {}
            case_payload: dict[str, Any] = {
                "case_id": case.id,
                "trail": [trail_to_json(t) for t in trails],
                "stages": {},
            }
            for stage in STAGES_WITH_LIST_METRICS:
                row = evaluate_case_stage(case, resp, stage, refs, doc_id_map=doc_map)
                stage_rows[stage].append(row)
                by_stage[stage] = row
                case_payload["stages"][stage.value] = {
                    "hit_at": row.hit_at,
                    "recall_at": {str(k): v for k, v in row.recall_at.items()},
                    "mrr": row.mrr,
                    "ndcg_at_10": row.ndcg_at_10,
                }
                if row.drex_filter_precision is not None:
                    case_payload["stages"][stage.value]["filter_precision"] = (
                        row.drex_filter_precision
                    )
            per_case.append(case_payload)
            failures.extend(failures_for_report(case, by_stage))

    evaluated = len(per_case)
    funnel = aggregate_funnel(all_trails)
    latency = summarize_latency([r.timings_ms for r in responses])
    cost = summarize_cost(responses)
    report = RunReport(
        run_id=run_id,
        golden_version=version,
        git_commit=commit,
        backend_url=config.backend_url,
        config={
            "top_k": config.top_k,
            "golden": str(
                golden_path.relative_to(paths.root)
                if golden_path.is_relative_to(paths.root)
                else golden_path
            ),
            "skip_ingest": config.skip_ingest,
        },
        case_count=len(cases),
        evaluated_count=evaluated,
        skipped_abstain=skipped_abstain,
        unmapped_doc_ids=count_unmapped_fragments(responses, mapping),
        failures=failures,
        per_case=per_case,
    )
    report.finalize(stage_rows, funnel=funnel, latency=latency, cost=cost)
    md, js = write_report(report, paths.reports_dir)
    exit_code = 0 if evaluated > 0 else 1
    return RunOutcome(report, md, js, exit_code)
