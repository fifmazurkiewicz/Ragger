import type { DocumentIngestResponse } from "../../api/types";
import { ingestStageLabel } from "./ingestTraceLabels";

export function DocumentIngestTracePanel({
  ingest,
  loading,
  error,
}: {
  ingest: DocumentIngestResponse | null;
  loading: boolean;
  error: string | null;
}) {
  return (
    <section
      aria-labelledby="ingest-trace-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="ingest-trace-heading" className="text-lg font-medium">
        Ślad ingestu
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        <code className="text-xs">
          GET /v1/documents/&#123;doc_id&#125;/ingest
        </code>{" "}
        (ING-08) — czasy i metryki kroków.
      </p>
      {loading ? (
        <p className="mt-3 text-sm text-slate-600" role="status">
          Ładowanie śladu…
        </p>
      ) : null}
      {error ? (
        <p className="mt-3 text-sm text-red-700" role="alert">
          {error}
        </p>
      ) : null}
      {!loading && !error && ingest?.trace?.steps.length === 0 ? (
        <p className="mt-3 text-sm text-slate-500" role="status">
          Brak zapisanych kroków (starszy job lub ingest w toku).
        </p>
      ) : null}
      {ingest?.trace && ingest.trace.steps.length > 0 ? (
        <ol className="mt-4 space-y-3">
          {ingest.trace.steps.map((step) => (
            <li
              key={`${step.stage}-${step.duration_ms}`}
              className="rounded-lg border border-slate-100 bg-slate-50 p-3"
            >
              <p className="text-sm font-medium text-slate-900">
                {ingestStageLabel(step.stage)}
                <span className="ml-2 font-normal text-slate-600">
                  {step.duration_ms} ms
                </span>
              </p>
              <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
                {step.metrics.pages != null ? (
                  <div>
                    <dt className="inline">Strony: </dt>
                    <dd className="inline font-mono">{step.metrics.pages}</dd>
                  </div>
                ) : null}
                {step.metrics.tables != null ? (
                  <div>
                    <dt className="inline">Tabele: </dt>
                    <dd className="inline font-mono">{step.metrics.tables}</dd>
                  </div>
                ) : null}
                {step.metrics.chunks != null ? (
                  <div>
                    <dt className="inline">Chunki: </dt>
                    <dd className="inline font-mono">{step.metrics.chunks}</dd>
                  </div>
                ) : null}
              </dl>
              {step.warnings.length > 0 ? (
                <ul className="mt-2 list-disc pl-5 text-xs text-amber-900">
                  {step.warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              ) : null}
            </li>
          ))}
        </ol>
      ) : null}
    </section>
  );
}
