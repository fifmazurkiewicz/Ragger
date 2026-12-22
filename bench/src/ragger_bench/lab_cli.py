"""`ragger-bench lab`: chunk size × top_k experiments (docs/eval/experiments-lab.md)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

import httpx

from .experiments import parse_pipeline
from .lab import (
    Budget,
    LabRun,
    ids_hash,
    plan_configs,
    run_lab,
    select_subset,
    spread,
)
from .lab_stack import LabStack, assert_own_ports
from .runner import git_head_commit, load_golden_cases
from .store import Paths, load_manifest, record_spend

TRIAL_CAP_USD = 0.05
DEFAULT_MAX_COST_USD = 0.50
# conservative per search: rerank ~0.002 + decision + embedding
DEFAULT_UNIT_COST_USD = 0.003
LEDGER = "lab-spend.yaml"


def _ints(text: str) -> list[int]:
    return [int(x) for x in text.split(",") if x.strip()]


def add_parser(sub: argparse._SubParsersAction) -> None:  # type: ignore[type-arg]
    lab = sub.add_parser("lab", help="laboratorium: rozmiar chunków × top_k → experiment-run.v1")
    lab.add_argument("--chunks", type=_ints, default=None, help="np. 600,1000,1500,2200")
    lab.add_argument("--top-ks", type=_ints, default=None, help="np. 1,3,5,8,12,20")
    lab.add_argument(
        "--grid", action="store_true", help="pełna siatka zamiast jeden-parametr-naraz"
    )
    lab.add_argument("--phase", choices=["retrieval", "answer"], default="retrieval")
    lab.add_argument("--subset", choices=["all", "lab-core", "abstain"], default="all")
    lab.add_argument("--golden", default="golden/golden-v1.yaml")
    lab.add_argument("--repeats", type=int, default=1, help="powtórzenia na przypadek (mediana)")
    lab.add_argument("--pipeline", type=parse_pipeline, default=None)
    lab.add_argument("--max-cost-usd", type=float, default=DEFAULT_MAX_COST_USD)
    lab.add_argument(
        "--approve-cost-usd",
        type=float,
        default=None,
        help="jawna zgoda człowieka na koszt; bez niej tylko --dry-run / --trial",
    )
    lab.add_argument(
        "--unit-cost-usd",
        type=float,
        default=None,
        help="koszt jednego wywołania (z --trial); bez niego koszt nieznany",
    )
    lab.add_argument(
        "--max-cases",
        type=int,
        default=None,
        help="co najwyżej N przypadków (równomiernie z podzbioru)",
    )
    lab.add_argument(
        "--strict-meter",
        action="store_true",
        help="budżet wg licznika konta dostawcy (zawyża: liczy ruch innych sesji)",
    )
    lab.add_argument("--dry-run", action="store_true")
    lab.add_argument(
        "--trial",
        action="store_true",
        help=f"próba kosztu: baza, 2 przypadki, limit {TRIAL_CAP_USD} USD",
    )
    lab.add_argument(
        "--qdrant-url", default=None, help="WŁASNY Qdrant (nie 6333), np. http://127.0.0.1:26333"
    )
    lab.add_argument(
        "--base-port", type=int, default=28000, help="pierwszy port własnych backendów"
    )
    lab.add_argument(
        "--env-file", type=Path, default=None, help="plik env dla backendu (nie jest czytany tutaj)"
    )
    lab.add_argument("--keep", action="store_true", help="nie usuwaj kolekcji/danych po przebiegu")
    lab.add_argument(
        "--out", type=Path, default=None, help="katalog wyniku (domyślnie reports/lab)"
    )


class OpenRouterMeter:
    """Real spend = growth of the account's usage counter (includes other traffic)."""

    def __init__(self, env_name: str = "OPENROUTER_API_KEY") -> None:
        self._key = os.environ.get(env_name, "").strip()
        if not self._key:
            raise RuntimeError(f"brak {env_name} w środowisku (uruchom z --env-file)")
        self._start = self._usage()

    def _usage(self) -> float:
        for path in ("/api/v1/key", "/api/v1/auth/key"):
            r = httpx.get(
                f"https://openrouter.ai{path}",
                headers={"Authorization": f"Bearer {self._key}"},
                timeout=15,
            )
            if r.status_code == 200:
                return float(r.json()["data"]["usage"])
        raise RuntimeError("OpenRouter: nie udało się odczytać zużycia klucza")

    def spent_usd(self) -> float:
        return max(0.0, self._usage() - self._start)


def _estimate(
    n_configs: int, n_cases: int, repeats: int, phase: str, unit: float | None
) -> dict[str, object]:
    calls = n_configs * (1 + n_cases * max(1, repeats) + (n_cases if phase == "answer" else 0))
    return {
        "configs": n_configs,
        "calls": calls,
        "unit_cost_usd": unit,
        "estimated_usd": round(calls * unit, 4) if unit is not None else None,
    }


def cmd_lab(args: argparse.Namespace, paths: Paths) -> int:
    golden = Path(args.golden)
    golden = golden if golden.is_absolute() else paths.root / golden
    version, all_cases = load_golden_cases(golden)
    cases = spread(select_subset(all_cases, args.subset), args.max_cases)
    configs = plan_configs(
        args.chunks or (600, 1000, 1500, 2200), args.top_ks or (1, 3, 5, 8, 12, 20), grid=args.grid
    )
    if args.trial:
        configs = [c for c in configs if (c.chunk_max_chars, c.top_k) == (1500, 5)]
        scored = [c for c in cases if not c.must_abstain][:2]
        cases = scored
    unit = args.unit_cost_usd if args.unit_cost_usd is not None else DEFAULT_UNIT_COST_USD
    plan = _estimate(len(configs), len(cases), args.repeats, args.phase, unit)
    print(
        json.dumps(
            {
                "plan": plan,
                "subset": args.subset,
                "n_cases": len(cases),
                "configs": [c.config_id for c in configs],
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    if args.dry_run:
        return 0
    cap = TRIAL_CAP_USD if args.trial else args.max_cost_usd
    if not args.trial:
        if args.approve_cost_usd is None:
            print(
                "✗ pełny przebieg wymaga --approve-cost-usd (zgoda człowieka na koszt); "
                "bez niej tylko --dry-run albo --trial",
                file=sys.stderr,
            )
            return 2
        if plan["estimated_usd"] and float(plan["estimated_usd"]) > args.approve_cost_usd:  # type: ignore[arg-type]
            print(
                f"✗ szacunek {plan['estimated_usd']} USD > zgoda {args.approve_cost_usd} USD",
                file=sys.stderr,
            )
            return 2
        cap = min(cap, args.approve_cost_usd)
    if not args.qdrant_url:
        print("✗ podaj WŁASNY Qdrant (--qdrant-url, nie 6333)", file=sys.stderr)
        return 2
    assert_own_ports(backend_port=args.base_port, qdrant_url=args.qdrant_url)

    meter = OpenRouterMeter()
    budget = Budget(
        max_cost_usd=cap, unit_cost_usd=unit, meter=meter, strict_meter=args.strict_meter
    )
    manifest = load_manifest(paths.manifest)
    needed = {ev.doc for c in cases for ev in c.expected_evidence}
    rows = [e for e in manifest.documents if e.id in needed]
    run_id = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    run = LabRun(
        run_id=run_id,
        git_sha=git_head_commit(paths.root.parent),
        phase=args.phase,
        golden_file=str(args.golden),
        golden_version=version,
        n_total=len(all_cases),
        subset=args.subset,
        subset_hash=ids_hash(cases),
        baseline_id="c1500-k5",
        budget=budget,
        created_at=dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    out_dir = args.out or paths.reports_dir / "lab"
    # the lab studies top_k above the default 5, so the rerank stage must keep that many
    rerank_top_n = min(30, max(5, *(c.top_k for c in configs)))
    run.rerank_top_n = rerank_top_n
    stack = LabStack(
        repo_root=paths.root.parent,
        corpus_dir=paths.corpus_dir,
        manifest=rows,
        qdrant_url=args.qdrant_url,
        run_id=run_id,
        base_port=args.base_port,
        env_file=args.env_file,
        keep=args.keep,
        rerank_top_n=rerank_top_n,
    )
    payload = run_lab(
        run=run,
        configs=configs,
        cases=cases,
        refs=manifest.by_ref(),
        backend_for=stack,
        pipeline=args.pipeline,
        repeats=args.repeats,
        out_path=out_dir / f"{run_id}.json",
        answer_cases=cases if args.phase == "answer" else None,
    )
    spent = payload["budget"]["spent_usd"]
    calls = payload["budget"]["calls"]
    record_spend(
        paths.root / "golden" / LEDGER,
        {
            "id": run_id,
            "calls": calls,
            "cost_usd": spent,
            "note": "trial" if args.trial else f"lab {args.phase} {args.subset}",
            "unit_cost_usd": unit,
            "measured_account_delta_usd": payload["budget"]["measured_account_delta_usd"],
        },
    )
    print(f"Wynik: {out_dir / (run_id + '.json')}\nWydano: {spent} USD ({calls} wywołań)")
    print(
        "Licznik konta (informacyjnie, opóźniony, z ruchem innych sesji): "
        f"{payload['budget']['measured_account_delta_usd']} USD"
    )
    return 1 if payload["budget"]["aborted"] else 0
