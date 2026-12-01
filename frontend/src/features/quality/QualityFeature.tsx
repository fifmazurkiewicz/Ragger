import { useState } from "react";
import {
  compareSmokeReports,
  type SmokeCompareResult,
} from "./compareSmokeReports";
import {
  HIT_COLUMNS,
  type BenchReport,
  type BenchStageId,
} from "./benchReportTypes";
import type { SmokeReport } from "./smokeReportTypes";

const STAGE_LABELS: Record<BenchStageId, string> = {
  bm25: "BM25",
  knn: "kNN",
  rrf: "RRF",
};

function formatPct(value: number | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(0)}%`;
}

export function QualityFeature({
  report,
  baseline,
  currentSmoke,
  onRefresh,
  refreshBusy,
  refreshError,
  reportSource,
  onRunSmoke,
  runSmokeBusy,
  runSmokeError,
  runSmokeSuccess,
}: {
  report: BenchReport | null;
  baseline: SmokeReport | null;
  currentSmoke: SmokeReport | null;
  onRefresh?: () => void;
  refreshBusy?: boolean;
  refreshError?: string | null;
  reportSource?: "api" | "bundle";
  onRunSmoke?: () => void;
  runSmokeBusy?: boolean;
  runSmokeError?: string | null;
  runSmokeSuccess?: string | null;
}) {
  const [compareResult, setCompareResult] = useState<SmokeCompareResult | null>(
    null,
  );
  const [compareBusy, setCompareBusy] = useState(false);

  const runQa08Compare = () => {
    setCompareBusy(true);
    try {
      if (!baseline || !currentSmoke) {
        setCompareResult({
          ok: false,
          error: "Brak raportu baseline lub bieżącego smoke w repo.",
        });
        return;
      }
      setCompareResult(compareSmokeReports(baseline, currentSmoke));
    } finally {
      setCompareBusy(false);
    }
  };

  if (!report) {
    return (
      <section
        aria-labelledby="quality-empty-heading"
        className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-600"
      >
        <h2
          id="quality-empty-heading"
          className="text-lg font-medium text-slate-900"
        >
          Brak raportu smoke w repozytorium
        </h2>
        <p className="mt-2">
          Oczekiwany plik JSON w <code className="text-xs">bench/reports/</code>{" "}
          z <code className="text-xs">golden_version: golden-smoke-1pct</code>.
        </p>
        <p className="mt-2 text-xs text-slate-500">
          <strong>Uruchom smoke 1%</strong> odpala{" "}
          <code className="text-[11px]">golden-smoke-1pct</code> przeciw
          lokalnemu backendowi (
          <code className="text-[11px]">127.0.0.1:8000</code>
          ). Wymaga sesji admina. Alternatywa CLI:{" "}
          <code className="text-[11px]">./scripts/run-smoke-1pct.sh</code>.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          {onRunSmoke ? (
            <button
              type="button"
              disabled={runSmokeBusy || refreshBusy}
              onClick={onRunSmoke}
              className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {runSmokeBusy ? "Uruchamiam smoke…" : "Uruchom smoke 1%"}
            </button>
          ) : null}
          {onRefresh ? (
            <button
              type="button"
              disabled={refreshBusy || runSmokeBusy}
              onClick={onRefresh}
              className="min-h-11 rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
            >
              {refreshBusy ? "Odświeżam…" : "Odśwież"}
            </button>
          ) : null}
        </div>
        {runSmokeSuccess ? (
          <p role="status" className="mt-2 text-xs text-emerald-800">
            {runSmokeSuccess}
          </p>
        ) : null}
        {runSmokeError ? (
          <p role="alert" className="mt-2 text-xs text-red-800">
            {runSmokeError}
          </p>
        ) : null}
        {refreshError ? (
          <p role="alert" className="mt-2 text-xs text-amber-800">
            {refreshError}
          </p>
        ) : null}
      </section>
    );
  }

  const stages: BenchStageId[] = ["bm25", "knn", "rrf"];

  return (
    <section aria-labelledby="quality-smoke-heading" className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="quality-smoke-heading" className="text-lg font-medium">
            Smoke 1% · hit@k
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            Uruchom smoke 1% wywołuje{" "}
            <code className="text-[11px]">golden-smoke-1pct</code> na backendzie
            w kontenerze (<code className="text-[11px]">127.0.0.1:8000</code>).
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {onRunSmoke ? (
            <button
              type="button"
              disabled={runSmokeBusy || refreshBusy}
              onClick={onRunSmoke}
              className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {runSmokeBusy ? "Uruchamiam smoke…" : "Uruchom smoke 1%"}
            </button>
          ) : null}
          {onRefresh ? (
            <button
              type="button"
              disabled={refreshBusy || runSmokeBusy}
              onClick={onRefresh}
              className="min-h-11 rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
            >
              {refreshBusy ? "Odświeżam…" : "Odśwież"}
            </button>
          ) : null}
        </div>
      </div>
      {runSmokeSuccess ? (
        <p role="status" className="text-xs text-emerald-800">
          {runSmokeSuccess}
        </p>
      ) : null}
      {runSmokeError ? (
        <p role="alert" className="text-xs text-red-800">
          {runSmokeError}
        </p>
      ) : null}
      {refreshError ? (
        <p role="alert" className="text-xs text-amber-800">
          {refreshError}
        </p>
      ) : null}
      <dl className="grid gap-1 text-sm text-slate-600 sm:grid-cols-2">
        <div>
          <dt className="text-xs uppercase tracking-wide text-slate-500">
            Run
          </dt>
          <dd className="font-mono text-slate-800">{report.run_id}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wide text-slate-500">
            Case’y
          </dt>
          <dd>
            {report.evaluated_count}/{report.case_count} ocenionych
          </dd>
        </div>
      </dl>
      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="min-w-full text-left text-sm">
          <caption className="sr-only">
            Metryki hit@k dla smoke golden-smoke-1pct
          </caption>
          <thead className="bg-slate-50 text-xs uppercase text-slate-600">
            <tr>
              <th scope="col" className="px-3 py-2 font-medium">
                Etap
              </th>
              {HIT_COLUMNS.map((k) => (
                <th key={k} scope="col" className="px-3 py-2 font-medium">
                  hit@{k}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {stages.map((stage) => (
              <tr key={stage} className="border-t border-slate-100">
                <th
                  scope="row"
                  className="px-3 py-2 font-medium text-slate-800"
                >
                  {STAGE_LABELS[stage]}
                </th>
                {HIT_COLUMNS.map((k) => (
                  <td key={k} className="px-3 py-2 tabular-nums text-slate-700">
                    {formatPct(report.metrics[stage]?.[`hit@${k}`])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
        <h3 className="text-sm font-medium text-slate-900">
          QA-08 · vs baseline
        </h3>
        <p className="mt-1 text-xs text-slate-600">
          Lokalne porównanie (offline) raportu{" "}
          <code className="text-[11px]">qa08-baseline-smoke-1pct.json</code> z
          ostatnim <code className="text-[11px]">golden-smoke-1pct</code> — jak{" "}
          <code className="text-[11px]">ragger-bench compare</code>.
        </p>
        <button
          type="button"
          disabled={compareBusy || !baseline || !currentSmoke}
          onClick={runQa08Compare}
          className="mt-3 min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {compareBusy ? "Porównuję…" : "Porównaj vs baseline"}
        </button>
        {baseline && currentSmoke ? (
          <p className="mt-2 font-mono text-xs text-slate-500">
            baseline: {baseline.run_id} · bieżący: {currentSmoke.run_id}
          </p>
        ) : null}
      </div>

      {compareResult ? <Qa08ComparePanel result={compareResult} /> : null}

      <p className="text-xs text-slate-500">
        Źródło: <code>bench/reports/{report.run_id}.json</code>
        {reportSource === "api"
          ? " (live z API admina)."
          : " (fallback: bundel przy buildzie UI)."}{" "}
        Pełny golden v1 — zakładka docelowa UI-06.
      </p>
    </section>
  );
}

function Qa08ComparePanel({ result }: { result: SmokeCompareResult }) {
  if (!result.ok) {
    return (
      <p role="alert" className="text-sm text-red-800">
        {result.error}
      </p>
    );
  }

  const pass = result.verdict === "PASS";

  return (
    <section
      aria-labelledby="qa08-result-heading"
      className={`rounded-lg border p-4 ${
        pass
          ? "border-emerald-200 bg-emerald-50"
          : "border-amber-200 bg-amber-50"
      }`}
    >
      <h3
        id="qa08-result-heading"
        className="text-sm font-semibold text-slate-900"
      >
        Werdykt QA-08:{" "}
        <span
          className={pass ? "text-emerald-900" : "text-amber-950"}
          role="status"
        >
          {result.verdict}
        </span>
      </h3>
      <div className="mt-3 overflow-x-auto rounded border border-slate-200 bg-white">
        <table className="min-w-full text-left text-xs sm:text-sm">
          <caption className="sr-only">
            Tabela delt metryk smoke vs baseline
          </caption>
          <thead className="bg-slate-50 text-xs uppercase text-slate-600">
            <tr>
              <th className="px-2 py-1.5 font-medium">Etap</th>
              <th className="px-2 py-1.5 font-medium">Metryka</th>
              <th className="px-2 py-1.5 font-medium">Baseline</th>
              <th className="px-2 py-1.5 font-medium">Bieżący</th>
              <th className="px-2 py-1.5 font-medium">Delta</th>
            </tr>
          </thead>
          <tbody>
            {result.rows.map((row) => (
              <tr
                key={`${row.stage}-${row.metric}`}
                className={
                  row.regressed
                    ? "bg-amber-50/80 text-amber-950"
                    : "border-t border-slate-100"
                }
              >
                <td className="px-2 py-1.5 font-medium">{row.stage}</td>
                <td className="px-2 py-1.5 font-mono">{row.metric}</td>
                <td className="px-2 py-1.5 tabular-nums">{row.baseline}</td>
                <td className="px-2 py-1.5 tabular-nums">{row.current}</td>
                <td className="px-2 py-1.5 tabular-nums">{row.delta}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {result.affected.length > 0 ? (
        <ul className="mt-3 list-inside list-disc text-xs text-amber-950">
          {result.affected.map((item) => (
            <li key={item} className="font-mono">
              {item}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
