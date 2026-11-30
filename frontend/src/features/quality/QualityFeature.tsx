import {
  HIT_COLUMNS,
  type BenchReport,
  type BenchStageId,
} from "./benchReportTypes";

const STAGE_LABELS: Record<BenchStageId, string> = {
  bm25: "BM25",
  knn: "kNN",
  rrf: "RRF",
};

function formatPct(value: number | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(0)}%`;
}

export function QualityFeature({ report }: { report: BenchReport | null }) {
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
          Uruchom:{" "}
          <code className="text-[11px]">
            uv run ragger-bench run --golden golden/golden-smoke-1pct.yaml
          </code>
        </p>
      </section>
    );
  }

  const stages: BenchStageId[] = ["bm25", "knn", "rrf"];

  return (
    <section aria-labelledby="quality-smoke-heading" className="space-y-4">
      <h2 id="quality-smoke-heading" className="text-lg font-medium">
        Smoke 1% · hit@k
      </h2>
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
      <p className="text-xs text-slate-500">
        Źródło: <code>bench/reports/{report.run_id}.json</code> (zbundlowane
        przy buildzie UI). Pełny golden v1 — zakładka docelowa UI-06.
      </p>
    </section>
  );
}
