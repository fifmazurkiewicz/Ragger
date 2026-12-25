"""ragger-bench CLI: validate, extract, generate, review, promote, run, compare."""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import math
import os
import re
import sys
import webbrowser
from pathlib import Path

from .experiments import parse_pipeline
from .models import Candidate, Kind, Manifest
from .store import (
    CandidateFileError,
    Paths,
    load_candidates,
    load_manifest,
    load_yaml,
    record_spend,
    spent_total,
    update_candidates,
)
from .validate import PageCache, Report, validate_file


def _print_report(report: Report) -> int:
    for where, msg in report.errors:
        print(f"  ✗ {where}: {msg}")
    status = "OK" if report.ok else f"{len(report.errors)} błędów"
    print(f"Sprawdzono {report.checked} case'ów: {status}")
    return 0 if report.ok else 1


def cmd_validate(args: argparse.Namespace, paths: Paths) -> int:
    refs = load_manifest(paths.manifest).by_ref()
    pages = None if args.schema_only else PageCache(paths.pages_dir)
    path = Path(args.file)
    data = load_yaml(path)
    if isinstance(data, dict) and data.get("status") == "draft":
        print(
            f"⚠ ROBOCZY golden set ({data.get('version')}): review_status: "
            f"{data.get('review_status')} — niezweryfikowany przez właściciela"
        )
    return _print_report(validate_file(path, refs, pages))


def cmd_import(args: argparse.Namespace, paths: Paths) -> int:
    from .importer import import_manifest, merge
    from .store import atomic_write, dump_yaml

    imported = import_manifest(Path(args.source), paths.corpus_dir, args.bank_id)
    current = load_manifest(paths.manifest) if paths.manifest.exists() else Manifest(documents=[])
    merged = merge(current, imported)
    atomic_write(paths.manifest, dump_yaml(merged.model_dump(mode="json")))
    undated = sum(1 for e in imported if e.version_date is None)
    print(f"Zaimportowano {len(imported)} dokumentów ({undated} bez daty) → {paths.manifest}")
    return 0


def cmd_extract(args: argparse.Namespace, paths: Paths) -> int:
    from .extract import extract

    manifest = load_manifest(paths.manifest)
    failed = 0
    for entry in manifest.documents:
        if args.doc and entry.id not in args.doc:
            continue
        try:
            built = extract(entry, paths.corpus_dir, paths.pages_dir, force=args.force)
            print(f"  {'✓' if built else '='} {entry.id}")
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            failed += 1
            print(f"  ✗ {entry.id}: {exc}")
    return 1 if failed else 0


def _golden_ids(paths: Paths) -> set[str]:
    ids: set[str] = set()
    for f in sorted((paths.root / "golden").glob("golden-v*.yaml")):
        data = load_yaml(f) or {}
        ids |= {str(c.get("id")) for c in data.get("cases") or [] if isinstance(c, dict)}
    return ids


def cmd_generate(args: argparse.Namespace, paths: Paths) -> int:
    from .generate import (
        DEFAULT_MODEL,
        FEES_MIX,
        LLMError,
        OpenRouterLLM,
        estimate_cost,
        generate,
        known_prices,
        plan_quotas,
        scope_docs,
    )

    manifest = load_manifest(paths.manifest)
    existing = load_candidates(paths.candidates)
    banks = sorted({d.bank for d in manifest.documents})
    focus = args.focus
    quotas = (
        plan_quotas(args.total, FEES_MIX, banks=len(banks))
        if focus
        else plan_quotas(args.total, banks=len(banks))
    )
    if focus:
        n_docs = len(scope_docs(manifest.documents, focus))
        print(f"Fokus: {focus} — tylko taryfy (type: toip, {n_docs} dok.), strony z tabelami opłat")
    print("Plan:", ", ".join(f"{k.value}={v}" for k, v in quotas.items()))
    print(
        f"Model: {args.model or DEFAULT_MODEL}; maks. wywołań: {args.max_calls}; "
        f"banki: {', '.join(banks) or '—'}; istniejących kandydatów: {len(existing)}"
    )
    if len(banks) < 2:
        print("Jeden bank w korpusie: bez pytań comparison (golden v1 = PKO BP, D-98).")
    if args.dry_run:
        est = estimate_cost(
            manifest.documents,
            PageCache(paths.pages_dir),
            quotas,
            max_calls=args.max_calls,
            focus=focus,
        )
        if est is None:
            print("Szacunek kosztu: brak tekstu stron — najpierw `ragger-bench extract`.")
        else:
            print(
                f"Szacunek kosztu ({args.model or DEFAULT_MODEL}, cennik z 2026-11-29): "
                f"~{est.expected_calls} wywołań × ~{est.avg_input_tokens} tok. wejścia "
                f"≈ ${est.expected_usd:.2f}; maksimum przy {est.max_calls} wywołaniach "
                f"≈ ${est.worst_usd:.2f} (orientacyjnie: ~3,5 znaku/token, 250 tok./kandydata)"
            )
        return 0
    model = args.model or DEFAULT_MODEL
    if not known_prices(model):
        print(
            f"✗ brak cennika dla {model}: limit kosztu działa tylko dla {DEFAULT_MODEL}",
            file=sys.stderr,
        )
        return 2
    spent = spent_total(paths.spend)
    remaining = args.max_cost_usd - spent
    print(
        f"Budżet: ${args.max_cost_usd:.2f} łącznie, wydano dotąd ${spent:.4f}, "
        f"zostaje ${remaining:.4f}"
    )
    if remaining <= 0:
        print("✗ budżet wyczerpany — żadnych płatnych wywołań", file=sys.stderr)
        return 2
    try:
        llm = OpenRouterLLM(os.environ.get("OPENROUTER_API_KEY", ""), model=model)
    except LLMError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 2

    def persist(batch: list[Candidate]) -> None:
        def append(current: list[Candidate]) -> list[Candidate]:
            ids = {c.case.id for c in current}
            fresh = [c for c in batch if c.case.id not in ids]
            for c in batch:
                if c.case.id in ids:
                    print(f"  ! pomijam {c.case.id}: id już istnieje w pliku")
            return [*current, *fresh]

        update_candidates(paths.candidates, append)

    run = {
        "id": dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ"),
        "model": model,
        "calls": 0,
        "cost_usd": 0.0,
    }

    def spend(cost: float) -> None:  # ledger updated after every paid call
        run["calls"] = int(run["calls"]) + 1
        run["cost_usd"] = round(float(run["cost_usd"]) + cost, 6)
        record_spend(paths.spend, run)

    result = generate(
        llm,
        manifest.documents,
        PageCache(paths.pages_dir),
        existing,
        quotas,
        max_calls=args.max_calls,
        max_cost_usd=remaining,
        on_spend=spend,
        seed=args.seed,
        focus=focus,
        reserved_ids=_golden_ids(paths),
        on_batch=persist,
        log=print,
    )
    print(
        f"Dodano {len(result.added)} kandydatów w {result.calls} wywołaniach: "
        f"{dict(result.per_kind())}"
    )
    print(f"Odrzucone: {dict(result.rejected)}")
    exact = result.calls - result.cost_estimated_calls
    print(
        f"Koszt: ${result.cost_usd:.4f} ({exact}/{result.calls} wywołań z kosztem podanym przez "
        f"OpenRouter, reszta liczona jako najgorszy przypadek); łącznie wydano "
        f"${spent + result.cost_usd:.4f} z budżetu ${args.max_cost_usd:.2f}"
    )
    if result.skipped:
        print(f"Pominięte typy: {result.skipped}")
    if result.stopped:
        print(f"Koniec: {result.stopped}")
    return 1 if result.stopped.startswith("przerwano") else 0


def cmd_review(args: argparse.Namespace, paths: Paths) -> int:
    from .review import HOST, ReviewApp, serve

    app = ReviewApp(
        paths.candidates, load_manifest(paths.manifest).by_ref(), PageCache(paths.pages_dir)
    )
    server = serve(app, args.port)
    url = f"http://{HOST}:{server.server_address[1]}/"
    print(f"Przegląd: {url} (Ctrl+C kończy)")
    if not args.no_browser:
        webbrowser.open(url)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0


def cmd_sync(args: argparse.Namespace, paths: Paths) -> int:
    from .experiments import connection, item, sync
    from .runner import load_golden_cases

    _, cases = load_golden_cases(paths.golden)
    if args.dry_run:
        for case in cases[:1]:
            print(f"golden-v1 / {case.id} / {item(case)['id']}")
        return 0
    client = connection(required=True)
    assert client is not None
    with client:
        sync(client, cases)
    print(f"golden-v1: {len(cases)}")
    return 0


def cmd_run(args: argparse.Namespace, paths: Paths) -> int:
    from .ingest import IngestError
    from .runner import RunConfig, run_benchmark

    golden_path = Path(args.golden)
    if not golden_path.is_absolute():
        golden_path = paths.root / golden_path
    if args.dry_run:
        from .experiments import item_id, pipeline_metadata
        from .runner import load_golden_cases

        _, cases = load_golden_cases(golden_path)
        print(
            json.dumps(
                {
                    "dataset": "golden-v1",
                    "case": item_id(cases[0].id),
                    "pipeline": pipeline_metadata(args.pipeline, args.top_k),
                },
                ensure_ascii=False,
            )
        )
        return 0
    config = RunConfig(
        backend_url=args.backend,
        golden_path=golden_path,
        pipeline=args.pipeline,
        skip_ingest=args.skip_ingest,
        ingest_only=args.ingest_only,
        top_k=args.top_k,
        api_key_env=args.api_key_env,
    )
    try:
        outcome = run_benchmark(paths, config)
    except (IngestError, RuntimeError, ValueError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    print(f"Raport: {outcome.md_path}\n        {outcome.json_path}")
    m = outcome.report.metrics.get("rrf", {})
    if m:
        print(
            f"RRF hit@1={m.get('hit@1', 0):.2%} hit@5={m.get('hit@5', 0):.2%} "
            f"hit@10={m.get('hit@10', 0):.2%}"
        )
    router = outcome.report.router
    if router["labeled"]:
        print(
            f"Router query_class: {router['correct']}/{router['labeled']} "
            f"({router['accuracy']:.1%})"
        )
    return outcome.exit_code


def cmd_router(args: argparse.Namespace, paths: Paths) -> int:
    from .router_probe import run_router_probe, write_probe_report

    golden = Path(args.golden)
    if not golden.is_absolute():
        golden = paths.root / golden
    try:
        report = run_router_probe(
            paths,
            backend_url=args.backend,
            golden_path=golden,
            api_key_env=args.api_key_env,
        )
    except (RuntimeError, ValueError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    md, js = write_probe_report(report, paths.reports_dir)
    metrics = report.metrics
    print(f"Raport: {md}\n        {js}")
    print(
        f"Trafność query_class: {metrics['correct']}/{metrics['labeled']} "
        f"({metrics['accuracy']:.1%})"
    )
    return 1 if metrics["mismatches"] or report.failures else 0


def cmd_compare(args: argparse.Namespace, _paths: Paths) -> int:
    from .compare import compare_files

    markdown, regressed = compare_files(args.baseline, args.current, args.tolerance)
    print(markdown, end="")
    return int(regressed)


def cmd_promote(args: argparse.Namespace, paths: Paths) -> int:
    from .promote import promote

    if not re.fullmatch(r"golden-v\d+", args.version):
        print("✗ --version musi mieć postać golden-vN", file=sys.stderr)
        return 2
    out = paths.root / "golden" / f"{args.version}.yaml"
    try:
        n, report = promote(
            load_candidates(paths.candidates),
            out,
            load_manifest(paths.manifest).by_ref(),
            PageCache(paths.pages_dir),
            version=args.version,
            force=args.force,
            draft_limit=args.draft,
        )
    except FileExistsError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    code = _print_report(report)
    if code == 0:
        kind = "ROBOCZY (review_status: pending)" if args.draft is not None else "zweryfikowany"
        print(f"Zapisano {n} case'ów do {out} — {kind} (cel 80–100)")
    return code


def _budget(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("budżet musi być skończoną liczbą > 0")
    return value


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("wymagana liczba ≥ 1")
    return value


def cmd_router_eval(args: argparse.Namespace, paths: Paths) -> int:
    """RT-03: offline accuracy of router labels (predictions come from an owner run)."""
    from ragger_bench.router_eval import evaluate, load_predictions, load_router_set, render

    cases_path = Path(args.cases)
    if not cases_path.is_absolute():
        cases_path = paths.root / cases_path
    report = evaluate(load_router_set(cases_path), load_predictions(Path(args.predictions)))
    print(render(report))
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if report["accuracy"] >= args.min_accuracy else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ragger-bench", description=__doc__)
    p.add_argument("--root", type=Path, default=None, help="katalog bench/ (domyślnie pakietu)")
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="waliduj golden set albo plik kandydatów")
    v.add_argument("file")
    v.add_argument("--schema-only", action="store_true", help="bez sprawdzania cytatów (CI)")

    i = sub.add_parser(
        "import", help="dołącz manifest banku z katalogu danych (np. ../dane/PKOBP/manifest.yaml)"
    )
    i.add_argument("source")
    i.add_argument("--bank-id", default=None, help="slug banku, np. pko (domyślnie z pola bank)")

    e = sub.add_parser("extract", help="Docling → bench/corpus/pages/<doc>.json")
    e.add_argument("--doc", action="append", help="tylko wskazane id (można powtarzać)")
    e.add_argument("--force", action="store_true")

    g = sub.add_parser("generate", help="generuj kandydatów przez OpenRouter (płatne)")
    g.add_argument("--total", type=int, default=150)
    g.add_argument("--max-calls", type=int, default=80)
    g.add_argument("--model", default=None)
    g.add_argument("--seed", type=int, default=0)
    g.add_argument(
        "--focus",
        choices=["fees"],
        default=None,
        help="fees: pytania o kwoty/stawki nazwanych produktów, tylko z taryf (type: toip)",
    )
    g.add_argument("--dry-run", action="store_true", help="pokaż plan bez wywołań LLM")
    g.add_argument(
        "--max-cost-usd",
        type=_budget,
        default=0.99,
        help="łączny budżet USD dla wszystkich przebiegów (golden/spend.yaml); przerywa, "
        "zanim kolejne wywołanie mogłoby go przekroczyć",
    )

    r = sub.add_parser("review", help="lokalny widok przeglądu na 127.0.0.1")
    r.add_argument("--port", type=int, default=8767)
    r.add_argument("--no-browser", action="store_true")

    sync = sub.add_parser("sync", help="golden-v1 → Langfuse")
    sync.add_argument("--dry-run", action="store_true")
    run = sub.add_parser("run", help="golden set → /v1/search → hit@k/recall (QA-22)")
    run.add_argument(
        "--backend",
        default="http://127.0.0.1:8000",
        help="URL backendu (ingest + search)",
    )
    run.add_argument(
        "--golden", default="golden/golden-v1.yaml", help="plik golden względem bench/"
    )
    run.add_argument("--skip-ingest", action="store_true", help="użyj corpus/doc_id_map.yaml")
    run.add_argument("--ingest-only", action="store_true", help="tylko upload korpusu i mapa UUID")
    run.add_argument(
        "--api-key-env",
        default=None,
        metavar="ZMIENNA",
        help="nazwa zmiennej środowiskowej z kluczem API (Authorization: Bearer); sam klucz nie trafia do argv ani raportu",
    )
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="pokaż eksperyment dla pierwszego przypadku bez wywołań sieciowych",
    )
    run.add_argument("--pipeline", type=parse_pipeline, help="ustawienia lejka jako obiekt JSON")
    run.add_argument("--top-k", type=_positive_int, default=30, help="top_k w /v1/search")

    router = sub.add_parser(
        "router",
        help="RT-03 thin: live /v1/search probe (smoke); offline metryki → router-eval",
    )
    router.add_argument("--backend", default="http://127.0.0.1:8000")
    router.add_argument(
        "--golden",
        default="golden/golden-router-smoke.yaml",
        help="plik golden router względem bench/",
    )
    router.add_argument(
        "--api-key-env",
        default=None,
        metavar="ZMIENNA",
        help="nazwa zmiennej środowiskowej z kluczem API (Authorization: Bearer)",
    )

    compare = sub.add_parser("compare", help="offline QA-08: dwa raporty golden-smoke-1pct")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("current", type=Path)
    compare.add_argument(
        "--tolerance",
        type=float,
        default=0,
        help="maksymalny spadek bezwzględny (0..1), domyślnie 0",
    )

    rev = sub.add_parser(
        "router-eval",
        help="offline RT-03: trafność klas routera (predykcje z przebiegu właściciela)",
    )
    rev.add_argument("predictions", help="JSON {id_przypadku: klasa}")
    rev.add_argument("--cases", default="golden/router-v1.yaml", help="względem bench/")
    rev.add_argument("--json", default=None, help="zapisz raport JSON")
    rev.add_argument(
        "--min-accuracy", type=float, default=0.0, help="poniżej tego kod wyjścia 1 (0..1)"
    )

    pr = sub.add_parser("promote", help="zaakceptowani → golden/<wersja>.yaml")
    pr.add_argument("--version", default="golden-v1", help="np. golden-v2")
    pr.add_argument("--force", action="store_true", help="nadpisz istniejącą wersję")
    pr.add_argument(
        "--draft",
        type=_positive_int,
        default=None,
        metavar="N",
        help="roboczy set: pierwszych N poprawnych kandydatów, oznaczony jako niezweryfikowany",
    )
    from .lab_cli import add_parser as add_lab_parser

    add_lab_parser(sub)
    return p


def _lab(args: argparse.Namespace, paths: Paths) -> int:
    from .lab_cli import cmd_lab

    return cmd_lab(args, paths)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    paths = Paths(args.root) if args.root else Paths()
    handlers = {
        "sync": cmd_sync,
        "validate": cmd_validate,
        "import": cmd_import,
        "extract": cmd_extract,
        "generate": cmd_generate,
        "review": cmd_review,
        "promote": cmd_promote,
        "run": cmd_run,
        "router": cmd_router,
        "compare": cmd_compare,
        "router-eval": cmd_router_eval,
        "lab": _lab,
    }
    try:
        return handlers[args.cmd](args, paths)
    except (CandidateFileError, ValueError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

__all__ = ["Kind", "main"]
