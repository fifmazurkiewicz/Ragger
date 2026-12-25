"""Golden set benchmark driver (QA-22)."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from .experiments import connection, link, pipeline_metadata
from .ingest import doc_id_map_path, ingest_manifest_corpus, load_doc_id_map
from .match import DocIdMap
from .metrics import (
    CaseStageMetrics,
    build_evidence_trail,
    doc_id_map_from_dict,
    evaluate_case_stage,
    failures_for_report,
    stages_active,
)
from .models import GoldenCase
from .report import RunReport, write_report
from .router_metrics import RouterOutcome, aggregate_router, evaluate_router_case
from .search import SearchResponse, StageName
from .store import Paths, load_manifest, load_yaml


@dataclass
class RunConfig:
    backend_url: str = "http://127.0.0.1:8000"
    golden_path: Path | None = None
    skip_ingest: bool = False
    ingest_only: bool = False
    top_k: int = 30
    timeout_s: float = 120.0
    api_key_env: str | None = None  # NAZWA zmiennej środowiskowej; wartość nigdy do raportu

    pipeline: dict[str, Any] | None = None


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
    pipeline: dict[str, Any] | None = None,
) -> SearchResponse:
    # API-11 always returns stages on fragments; R0 principal is local without group ACL.
    body: dict[str, Any] = {"query": case.query, "top_k": top_k}
    if pipeline is not None:
        body["pipeline"] = pipeline
    resp = client.post("/v1/search", json=body)
    if resp.status_code == 422 and pipeline is not None:
        raise ValueError("backend odrzucił konfigurację lejka (422)")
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


def resolve_api_headers(api_key_env: str | None) -> dict[str, str]:
    """`Authorization: Bearer` z zmiennej środowiskowej (D-12); brak zmiennej = błąd."""
    if not api_key_env:
        return {}
    key = os.environ.get(api_key_env, "").strip()
    if not key:
        raise RuntimeError(f"zmienna środowiskowa {api_key_env} jest pusta lub nieustawiona")
    return {"Authorization": f"Bearer {key}"}


def run_benchmark(paths: Paths, config: RunConfig) -> RunOutcome:
    metadata = pipeline_metadata(config.pipeline, config.top_k)
    headers = resolve_api_headers(config.api_key_env)
    repo_root = paths.root.parent
    commit = git_head_commit(repo_root)
    golden_path = config.golden_path or paths.golden
    version, cases = load_golden_cases(golden_path)
    manifest = load_manifest(paths.manifest)
    needed_docs = {ev.doc for case in cases for ev in case.expected_evidence}
    manifest_rows = (
        [e for e in manifest.documents if e.id in needed_docs]
        if needed_docs
        else manifest.documents
    )
    refs = manifest.by_ref()
    run_id = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S%fZ")

    mapping: dict[str, str] = {}
    map_path = doc_id_map_path(paths.corpus_dir)
    dataset_id = ""
    if not config.ingest_only:
        preflight = connection()
        if preflight is None:
            print(
                "Tryb lokalny: brak kluczy Langfuse, eksperyment nie zostanie opublikowany.",
                file=sys.stderr,
            )
        else:
            with preflight:
                dataset_id = (
                    preflight.get("/api/public/v2/datasets/golden-v1")
                    .raise_for_status()
                    .json()["id"]
                )
    if config.skip_ingest:
        mapping = load_doc_id_map(map_path)
        if not mapping:
            raise RuntimeError("brak doc_id_map — uruchom bez --skip-ingest albo wgraj korpus")
    else:
        mapping = ingest_manifest_corpus(
            config.backend_url,
            manifest_rows,
            paths.corpus_dir,
            git_commit=commit,
            headers=headers,
        )

    if config.ingest_only:
        report = RunReport(
            run_id=run_id,
            golden_version=version,
            git_commit=commit,
            backend_url=config.backend_url,
            config={"ingest_only": True, "api_key_env": config.api_key_env},
            case_count=len(cases),
            evaluated_count=0,
            skipped_abstain=0,
            unmapped_doc_ids=0,
        )
        md, js = write_report(report, paths.reports_dir)
        return RunOutcome(report, md, js, 0)

    doc_map: DocIdMap | None = doc_id_map_from_dict(mapping) if mapping else None
    stage_rows: dict[StageName, list[CaseStageMetrics]] = {s: [] for s in StageName}
    failures: list[dict[str, object]] = []
    per_case: list[dict[str, Any]] = []
    responses: list[SearchResponse] = []
    router_outcomes: list[RouterOutcome] = []
    timing_buckets: dict[str, list[float]] = {}
    skipped_abstain = 0

    timeout = httpx.Timeout(config.timeout_s)
    experiment = f"{json.dumps(metadata, sort_keys=True, separators=(',', ':'))} {run_id}"
    publishing_failed = False
    with ExitStack() as stack:
        lf = connection()
        if lf is not None:
            stack.enter_context(lf)
        client = stack.enter_context(
            httpx.Client(base_url=config.backend_url.rstrip("/"), timeout=timeout, headers=headers)
        )
        for case in cases:
            started = time.time_ns()
            try:
                resp = _search(client, case, top_k=config.top_k, pipeline=config.pipeline)
            except RuntimeError as exc:
                failures.append(
                    {"case_id": case.id, "query": case.query[:120], "reasons": [str(exc)]}
                )
                continue
            if lf is not None:
                try:
                    link(
                        lf,
                        experiment,
                        dataset_id,
                        case,
                        resp.trace_id,
                        resp.model_dump(
                            mode="json",
                            include={
                                "query_class": True,
                                "abstain": True,
                                # IDs and scores only: no text or titles from the index.
                                "results": {
                                    "__all__": {"chunk_id", "doc_id", "page", "rank", "score"}
                                },
                            },
                        ),
                        started,
                    )
                except (httpx.HTTPError, RuntimeError):
                    failures.append(
                        {
                            "case_id": case.id,
                            "reasons": ["Langfuse: publikacja eksperymentu nie powiodła się"],
                        }
                    )
                    publishing_failed = True
            router_outcomes.append(evaluate_router_case(case, resp))
            if case.must_abstain:
                skipped_abstain += 1
                if publishing_failed:
                    break
                continue
            responses.append(resp)
            for key, value in resp.timings_ms.items():
                timing_buckets.setdefault(key, []).append(float(value))
            by_stage: dict[StageName, CaseStageMetrics] = {}
            active = stages_active(resp)
            case_payload: dict[str, Any] = {
                "case_id": case.id,
                "stages": {},
                "evidence_trail": {},
            }
            for stage in StageName:
                if stage not in active:
                    continue
                row = evaluate_case_stage(case, resp, stage, refs, doc_id_map=doc_map)
                stage_rows[stage].append(row)
                by_stage[stage] = row
                case_payload["stages"][stage.value] = {
                    "hit_at": row.hit_at,
                    "recall_at": {str(k): v for k, v in row.recall_at.items()},
                    "mrr": round(row.mrr, 4),
                    "ndcg@10": round(row.ndcg_at_10, 4),
                }
                case_payload["evidence_trail"][stage.value] = build_evidence_trail(
                    case, resp, stage, row, refs, doc_id_map=doc_map
                )
            per_case.append(case_payload)
            failures.extend(failures_for_report(case, by_stage))
            if publishing_failed:
                break

    evaluated = len(per_case)
    report = RunReport(
        run_id=run_id,
        golden_version=version,
        git_commit=commit,
        backend_url=config.backend_url,
        config={
            "experiment": experiment if lf is not None else None,
            "top_k": config.top_k,
            "golden": str(
                golden_path.relative_to(paths.root)
                if golden_path.is_relative_to(paths.root)
                else golden_path
            ),
            "skip_ingest": config.skip_ingest,
            "api_key_env": config.api_key_env,
        },
        case_count=len(cases),
        evaluated_count=evaluated,
        skipped_abstain=skipped_abstain,
        unmapped_doc_ids=count_unmapped_fragments(responses, mapping),
        failures=failures,
        per_case=per_case,
        router=aggregate_router(router_outcomes),
    )
    report.latency_ms = {
        key: round(sum(values) / len(values), 2) for key, values in timing_buckets.items()
    }
    report.finalize(stage_rows)
    md, js = write_report(report, paths.reports_dir)
    exit_code = 0 if evaluated > 0 and not publishing_failed else 1
    return RunOutcome(report, md, js, exit_code)
