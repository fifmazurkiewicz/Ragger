"""RG-experiments-runner: chunk size × top_k laboratory (docs/eval/experiments-lab.md).

Produces `experiment-run.v1` JSON. Pure planning/aggregation lives here; the HTTP drivers
take an `httpx.Client`, so tests run against `fake_api` and the CLI runs against a stack
started by `lab_stack` (own ports, own Qdrant collection, never the shared Raggers).
"""

from __future__ import annotations

import hashlib
import json
import random
import statistics
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import httpx

from .match import DocIdMap
from .metrics import evaluate_case_stage, stages_active
from .models import GoldenCase, ManifestEntry
from .normalize import normalize
from .search import SearchResponse, StageName
from .store import atomic_write

SCHEMA = "experiment-run.v1"
DEFAULT_CHUNKS = (600, 1000, 1500, 2200)
DEFAULT_TOP_KS = (1, 3, 5, 8, 12, 20)
BASE_CHUNK, BASE_TOP_K = 1500, 5
LAB_CORE_SIZE = 30
MIN_PAIRS = 30
ANSWER_WEIGHT = 4.0  # an answer call (LLM) costs several searches


# --- planning ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LabConfig:
    chunk_max_chars: int
    top_k: int

    @property
    def config_id(self) -> str:
        return f"c{self.chunk_max_chars}-k{self.top_k}"


def plan_configs(
    chunks: Iterable[int] = DEFAULT_CHUNKS,
    top_ks: Iterable[int] = DEFAULT_TOP_KS,
    *,
    grid: bool = False,
    base: tuple[int, int] = (BASE_CHUNK, BASE_TOP_K),
) -> list[LabConfig]:
    """Baseline first; one-at-a-time around it (4 + 6 - 1 = 9) or the full grid."""
    chunks, top_ks = sorted(set(chunks)), sorted(set(top_ks))
    if grid:
        pairs = [(c, k) for c in chunks for k in top_ks]
    else:
        pairs = [(c, base[1]) for c in chunks] + [(base[0], k) for k in top_ks]
    seen: dict[tuple[int, int], None] = {base: None}
    for pair in pairs:
        seen.setdefault(pair, None)
    return [LabConfig(c, k) for c, k in seen]


def spread(cases: list[GoldenCase], limit: int | None) -> list[GoldenCase]:
    """At most `limit` cases, evenly spaced over the id-sorted list (deterministic)."""
    ordered = sorted(cases, key=lambda c: c.id)
    if limit is None or limit >= len(ordered):
        return ordered
    step = len(ordered) / limit
    return [ordered[int(i * step)] for i in range(limit)]


def select_subset(cases: list[GoldenCase], name: str, *, seed: int = 0) -> list[GoldenCase]:
    if name == "all":
        return list(cases)
    if name == "abstain":
        return [c for c in cases if c.must_abstain]
    if name != "lab-core":
        raise ValueError(f"nieznany podzbiór: {name}")
    by_kind: dict[str, list[GoldenCase]] = {}
    for case in sorted(cases, key=lambda c: c.id):
        by_kind.setdefault(case.kind, []).append(case)
    rng = random.Random(seed)
    total = len(cases)
    picked: list[GoldenCase] = []
    for kind in sorted(by_kind):
        group = by_kind[kind]
        take = max(1, round(LAB_CORE_SIZE * len(group) / total))
        picked += rng.sample(group, min(take, len(group)))
    return sorted(picked, key=lambda c: c.id)[: max(LAB_CORE_SIZE, 1)]


def ids_hash(cases: list[GoldenCase]) -> str:
    return hashlib.sha256("\n".join(sorted(c.id for c in cases)).encode()).hexdigest()[:16]


# --- budget -----------------------------------------------------------------------


class BudgetExceeded(RuntimeError):
    pass


class CostMeter(Protocol):
    def spent_usd(self) -> float: ...


@dataclass
class Budget:
    """Aborts *before* a call that could exceed the limit.

    Enforcement uses a conservative estimate (weighted calls x `unit_cost_usd`): the
    provider's account counter lags and includes other sessions' traffic, so it is only
    *reported* (`measured_account_delta_usd`) unless `strict_meter` is set."""

    max_cost_usd: float
    unit_cost_usd: float = 0.0
    meter: CostMeter | None = None
    strict_meter: bool = False
    calls: int = 0
    weighted: float = 0.0
    _measured: float = 0.0

    def spent(self) -> float:
        estimate = self.weighted * self.unit_cost_usd
        return max(estimate, self._measured if self.strict_meter else 0.0)

    def before_call(self, weight: float = 1.0) -> None:
        if self.meter is not None and self.strict_meter:
            self._measured = self.meter.spent_usd()
        if self.spent() + weight * self.unit_cost_usd > self.max_cost_usd:
            raise BudgetExceeded(f"limit {self.max_cost_usd:.2f} USD: wydano {self.spent():.4f}")
        self.calls += 1
        self.weighted += weight

    def final(self) -> float:
        return round(self.spent(), 6)

    def measured_delta(self) -> float | None:
        if self.meter is None:
            return None
        self._measured = self.meter.spent_usd()
        return round(self._measured, 6)


# --- statistics -------------------------------------------------------------------


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    pos = (len(ordered) - 1) * p / 100
    lo, hi = int(pos), min(int(pos) + 1, len(ordered) - 1)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo), 2)


def bootstrap_ci(deltas: list[float], *, n: int = 2000, seed: int = 0) -> list[float]:
    if not deltas:
        return [0.0, 0.0]
    rng = random.Random(seed)
    means = sorted(statistics.fmean(rng.choices(deltas, k=len(deltas))) for _ in range(n))
    return [round(means[int(0.025 * n)], 4), round(means[int(0.975 * n) - 1], 4)]


def compare(
    hits: dict[str, dict[str, float]], baseline: str, metric: str = "hit_at_k"
) -> list[dict[str, Any]]:
    """Paired deltas per config vs baseline on the cases both scored."""
    out: list[dict[str, Any]] = []
    base = hits.get(baseline, {})
    for config_id, cur in hits.items():
        if config_id == baseline:
            continue
        pairs = [cur[c] - base[c] for c in cur if c in base]
        ci = bootstrap_ci(pairs)
        out.append(
            {
                "config_id": config_id,
                "vs": baseline,
                "metric": metric,
                "delta": round(statistics.fmean(pairs), 4) if pairs else 0.0,
                "ci95": ci,
                "n_pairs": len(pairs),
                "reliable": len(pairs) >= MIN_PAIRS and not (ci[0] <= 0 <= ci[1]),
            }
        )
    return out


# --- one case ---------------------------------------------------------------------


def _final_stage(resp: SearchResponse) -> StageName:
    return StageName.RERANK if StageName.RERANK in stages_active(resp) else StageName.RRF


def retrieval_row(
    case: GoldenCase,
    resp: SearchResponse,
    refs: dict[str, ManifestEntry],
    doc_map: DocIdMap | None,
) -> dict[str, Any]:
    row = evaluate_case_stage(case, resp, _final_stage(resp), refs, doc_id_map=doc_map)
    ranks = [o.best_rank for o in row.evidence if o.best_rank is not None]
    n_ev = max(len(case.expected_evidence), 1)
    return {
        "hit": bool(ranks),
        "first_evidence_rank": min(ranks) if ranks else None,
        "recall": round(len(ranks) / n_ev, 4),
        "mrr": round(row.mrr, 4),
        "ndcg_at_10": round(row.ndcg_at_10, 4),
    }


def error_code_of(response: httpx.Response) -> str:
    try:
        body = response.json()
        detail = body.get("detail") if isinstance(body.get("detail"), dict) else body
        return str(detail.get("error") or f"http_{response.status_code}")
    except (ValueError, AttributeError):
        return f"http_{response.status_code}"


def run_search_case(
    client: httpx.Client,
    case: GoldenCase,
    config: LabConfig,
    *,
    pipeline: dict[str, Any] | None,
    repeats: int,
    budget: Budget,
    refs: dict[str, ManifestEntry],
    doc_map: DocIdMap | None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"query": case.query, "top_k": config.top_k}
    if pipeline is not None:
        body["pipeline"] = pipeline
    walls: list[float] = []
    stage_ms: dict[str, list[float]] = {}
    first: SearchResponse | None = None
    error: str | None = None
    for _ in range(max(1, repeats)):
        budget.before_call()
        started = time.perf_counter()
        resp = client.post("/v1/search", json=body)
        walls.append((time.perf_counter() - started) * 1000)
        if resp.status_code != 200:
            error = error_code_of(resp)
            break
        parsed = SearchResponse.model_validate(resp.json())
        first = first or parsed
        for key, value in parsed.timings_ms.items():
            stage_ms.setdefault(key, []).append(float(value))
    out: dict[str, Any] = {
        "case_id": case.id,
        "kind": case.kind,
        "must_abstain": case.must_abstain,
        "latency_ms": round(statistics.median(walls), 2),
        "stage_ms": {k: round(statistics.median(v), 2) for k, v in stage_ms.items()},
        "degraded": list(first.degraded) if first else [],
        "error_code": error,
        "returned_chunk_ids": [f.chunk_id for f in first.results] if first else [],
        "context_chars": sum(len(f.text) for f in first.results) if first else 0,
        "hit": None,
        "first_evidence_rank": None,
        "recall": None,
        "mrr": None,
        "ndcg_at_10": None,
        "abstained": first.abstain if first else None,
    }
    if first is not None and not case.must_abstain:
        out.update(retrieval_row(case, first, refs, doc_map))
    return out


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    frames = []
    for block in text.strip().split("\n\n"):
        lines = block.split("\n")
        if len(lines) >= 2 and lines[0].startswith("event: "):
            frames.append((lines[0][7:], json.loads(lines[1].removeprefix("data: ") or "{}")))
    return frames


def run_answer_case(
    client: httpx.Client,
    case: GoldenCase,
    config: LabConfig,
    *,
    pipeline: dict[str, Any] | None,
    budget: Budget,
    doc_map: DocIdMap | None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "query": case.query,
        "top_k": config.top_k,
        "stream_tokens": True,
    }
    if pipeline is not None:
        body["pipeline"] = pipeline
    budget.before_call(ANSWER_WEIGHT)
    started = time.perf_counter()
    ttft: float | None = None
    chunks: list[str] = []
    with client.stream("POST", "/v1/answer", json=body) as resp:
        if resp.status_code != 200:
            resp.read()
            return {"case_id": case.id, "error_code": error_code_of(resp), "answer": None}
        for piece in resp.iter_text():
            if ttft is None and "event: token" in piece:
                ttft = (time.perf_counter() - started) * 1000
            chunks.append(piece)
    total_ms = (time.perf_counter() - started) * 1000
    events = parse_sse("".join(chunks))
    answer = next((d for e, d in reversed(events) if e == "answer"), None)
    if answer is None:
        return {"case_id": case.id, "error_code": "no_answer_event", "answer": None}
    text = normalize(str(answer.get("text", "")))
    facts = [normalize(f) for f in case.expected_facts]
    mapped = doc_map or (lambda _u: None)
    cited = {
        (mapped(str(s.get("doc_id"))), int(s.get("page", 0))) for s in answer.get("sources", [])
    }
    evidence = {(e.doc, e.page) for e in case.expected_evidence}
    abstained = bool(answer.get("abstain"))
    return {
        "case_id": case.id,
        "error_code": None,
        "answer": {
            "fact_hit": all(f in text for f in facts) if facts and not abstained else None,
            "citation_hit": bool(cited & evidence) if evidence else None,
            "abstained": abstained,
            "ttft_ms": round(ttft, 2) if ttft is not None else None,
            "total_ms": round(total_ms, 2),
            "grounding_removed": len((answer.get("grounding") or {}).get("removed", [])),
        },
    }


# --- aggregation ------------------------------------------------------------------


def _mean(values: list[float]) -> float:
    return round(statistics.fmean(values), 4) if values else 0.0


def summarize(rows: list[dict[str, Any]], top_k: int) -> dict[str, Any]:
    clean = [r for r in rows if not r["error_code"] and not r["degraded"]]
    scored = [r for r in clean if not r["must_abstain"]]
    abstain = [r for r in clean if r["must_abstain"]]
    stages: dict[str, list[float]] = {}
    for r in clean:
        for key, value in r["stage_ms"].items():
            stages.setdefault(key, []).append(value)
    lat = [r["latency_ms"] for r in clean]
    return {
        "n_cases": len(rows),
        "n_scored": len(scored),
        "n_abstain": len(abstain),
        "n_errors": sum(1 for r in rows if r["error_code"]),
        "n_degraded": sum(1 for r in rows if r["degraded"] and not r["error_code"]),
        "quality": {
            "hit_at_k": _mean([float(r["hit"]) for r in scored]),
            "recall_at_k": _mean([r["recall"] for r in scored]),
            "mrr": _mean([r["mrr"] for r in scored]),
            "ndcg_at_10": _mean([r["ndcg_at_10"] for r in scored]),
            "abstain_correct": _mean([float(bool(r["abstained"])) for r in abstain]),
        },
        "context_chars_mean": round(_mean([float(r["context_chars"]) for r in clean]), 1),
        "latency_ms": {
            "p50": percentile(lat, 50),
            "p95": percentile(lat, 95),
            "by_stage": {
                k: {"p50": percentile(v, 50), "p95": percentile(v, 95)}
                for k, v in sorted(stages.items())
            },
        },
    }


def by_kind(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for kind in sorted({r["kind"] for r in rows}):
        group = [r for r in rows if r["kind"] == kind and not r["error_code"] and not r["degraded"]]
        hits = [float(r["hit"]) for r in group if r["hit"] is not None]
        out[kind] = {
            "n": len(group),
            "hit_at_k": _mean(hits),
            "latency_p50_ms": percentile([r["latency_ms"] for r in group], 50),
        }
    return out


def summarize_answers(answers: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [a["answer"] for a in answers if a.get("answer")]
    facts = [float(a["fact_hit"]) for a in ok if a["fact_hit"] is not None]
    cites = [float(a["citation_hit"]) for a in ok if a["citation_hit"] is not None]
    abst = [a for a in ok if a["fact_hit"] is None]
    return {
        "answer_fact_hit": _mean(facts),
        "citation_hit": _mean(cites),
        "n_answers": len(ok),
        "n_answer_errors": len(answers) - len(ok),
        "abstained_rate": _mean([float(a["abstained"]) for a in ok]),
        "n_without_facts": len(abst),
        "ttft_p50_ms": percentile([a["ttft_ms"] for a in ok if a["ttft_ms"] is not None], 50),
        "answer_total_p50_ms": percentile([a["total_ms"] for a in ok], 50),
    }


# --- run --------------------------------------------------------------------------


@dataclass
class LabRun:
    run_id: str
    git_sha: str
    phase: str
    golden_file: str
    golden_version: str
    n_total: int
    subset: str
    subset_hash: str
    baseline_id: str
    budget: Budget
    configs: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    aborted: str | None = None
    created_at: str = ""
    top_k_mode: str = "separate_calls"
    rerank_top_n: int = 5

    def payload(self, hits: dict[str, dict[str, float]]) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "run_id": self.run_id,
            "created_at": self.created_at,
            "git_sha": self.git_sha,
            "phase": self.phase,
            "top_k_mode": self.top_k_mode,
            "backend": {"rerank_top_n": self.rerank_top_n},
            "golden": {
                "file": self.golden_file,
                "version": self.golden_version,
                "n_total": self.n_total,
                "subset": self.subset,
                "subset_ids_hash": self.subset_hash,
            },
            "baseline_config_id": self.baseline_id,
            "budget": {
                "max_cost_usd": self.budget.max_cost_usd,
                "spent_usd": self.budget.final(),
                "cost_basis": "estimate: weighted calls x unit_cost_usd",
                "unit_cost_usd": self.budget.unit_cost_usd,
                "measured_account_delta_usd": self.budget.measured_delta(),
                "calls": self.budget.calls,
                "aborted": self.aborted is not None,
                "abort_reason": self.aborted,
            },
            "configs": self.configs,
            "comparisons": compare(hits, self.baseline_id),
            "warnings": self.warnings,
        }


# A factory yields a ready backend for a chunk size: (client, ingest_seconds, ingest_stats)
BackendFactory = Callable[[int], "BackendHandle"]


@dataclass
class BackendHandle:
    client: httpx.Client
    collection: str
    doc_map: DocIdMap | None
    ingest: dict[str, Any]
    close: Callable[[], None] = lambda: None


def run_lab(
    *,
    run: LabRun,
    configs: list[LabConfig],
    cases: list[GoldenCase],
    refs: dict[str, ManifestEntry],
    backend_for: BackendFactory,
    pipeline: dict[str, Any] | None,
    repeats: int,
    out_path: Path,
    answer_cases: list[GoldenCase] | None = None,
) -> dict[str, Any]:
    hits: dict[str, dict[str, float]] = {}
    handle: BackendHandle | None = None
    current_chunk: int | None = None

    def flush() -> dict[str, Any]:
        payload = run.payload(hits)
        atomic_write(out_path, json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
        return payload

    try:
        for config in sorted(configs, key=lambda c: (c.chunk_max_chars, c.top_k)):
            if config.chunk_max_chars != current_chunk:
                if handle is not None:
                    handle.close()
                handle = backend_for(config.chunk_max_chars)
                current_chunk = config.chunk_max_chars
            assert handle is not None
            spent_before = run.budget.spent()
            # one unmeasured warm-up per config (not scored, charged to the budget)
            run.budget.before_call()
            handle.client.post("/v1/search", json={"query": cases[0].query, "top_k": config.top_k})
            rows = [
                run_search_case(
                    handle.client,
                    case,
                    config,
                    pipeline=pipeline,
                    repeats=repeats,
                    budget=run.budget,
                    refs=refs,
                    doc_map=handle.doc_map,
                )
                for case in cases
            ]
            summary = summarize(rows, config.top_k)
            if run.phase == "answer" and answer_cases is not None:
                answers = [
                    run_answer_case(
                        handle.client,
                        case,
                        config,
                        pipeline=pipeline,
                        budget=run.budget,
                        doc_map=handle.doc_map,
                    )
                    for case in answer_cases
                ]
                summary["quality"].update(summarize_answers(answers))
            hits[config.config_id] = {
                r["case_id"]: float(r["hit"])
                for r in rows
                if r["hit"] is not None and not r["error_code"] and not r["degraded"]
            }
            run.configs.append(
                {
                    "config_id": config.config_id,
                    "params": {
                        "chunk_max_chars": config.chunk_max_chars,
                        "top_k": config.top_k,
                        "pipeline": pipeline,
                    },
                    "collection": handle.collection,
                    "ingest": handle.ingest,
                    "summary": {
                        **summary,
                        "cost_usd": round(run.budget.spent() - spent_before, 6),
                    },
                    "by_kind": by_kind(rows),
                    "cases": rows,
                }
            )
            flush()
    except BudgetExceeded as exc:
        run.aborted = str(exc)
        run.warnings.append(f"przerwano budżetem: {exc}; wynik częściowy")
    finally:
        if handle is not None:
            handle.close()
    if any(c["summary"]["n_scored"] < MIN_PAIRS for c in run.configs):
        run.warnings.append(
            f"mniej niż {MIN_PAIRS} ocenianych przypadków w konfiguracji: wnioski nieufne"
        )
    run.warnings.append("różnice poniżej ~8 pp przy n≈70 to zwykle szum; patrz `reliable`")
    return flush()
