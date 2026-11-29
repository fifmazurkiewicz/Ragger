import type { DrexRejectedItem, StageEvent } from "../../api/types";
import {
  DREX_P_YES_THRESHOLD,
  SEARCH_BUDGET_MS,
  buildFunnelRows,
  formatCandidateFlow,
  formatElapsed,
  funnelSummaryLine,
  rowNarration,
} from "./funnelUtils";

export type SearchFunnelProps = {
  stageEvents: StageEvent[];
  timingsMs: Record<string, number>;
  degraded: string[];
  degradedLabels: Record<string, string>;
  drexRejected: DrexRejectedItem[];
  diagnosticMode: boolean;
  expanded: boolean;
  onToggleExpanded: () => void;
};

export function SearchFunnel({
  stageEvents,
  timingsMs,
  degraded,
  degradedLabels,
  drexRejected,
  diagnosticMode,
  expanded,
  onToggleExpanded,
}: SearchFunnelProps) {
  if (stageEvents.length === 0 && degraded.length === 0) return null;

  const totalMs = typeof timingsMs.total === "number" ? timingsMs.total : null;
  const summary = funnelSummaryLine(totalMs, degraded, degradedLabels);
  const showDetail = diagnosticMode || expanded;
  const rows = buildFunnelRows(stageEvents, timingsMs, degraded);
  const budgetExceeded = totalMs != null && totalMs > SEARCH_BUDGET_MS;

  return (
    <div className="mt-4 space-y-3">
      {degraded.length > 0 ? (
        <div
          role="status"
          className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900"
        >
          <span className="font-medium">Tryb awaryjny rankingu: </span>
          {degraded.map((d) => degradedLabels[d] ?? d).join(" · ")}
        </div>
      ) : null}

      {!diagnosticMode ? (
        <button
          type="button"
          className="min-h-11 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-left text-sm text-slate-800 hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
          aria-expanded={showDetail}
          onClick={onToggleExpanded}
        >
          {summary}
          <span className="ml-2 text-slate-500">
            {showDetail ? "(zwiń lejek)" : "(pokaż lejek)"}
          </span>
        </button>
      ) : (
        <p className="text-sm font-medium text-slate-800">{summary}</p>
      )}

      {showDetail ? (
        <section aria-labelledby="search-funnel-heading">
          <h3
            id="search-funnel-heading"
            className="text-sm font-medium text-slate-800"
          >
            Lejek wyszukiwania
          </h3>
          <div
            className="mt-2 overflow-x-auto rounded-lg border border-slate-200"
            aria-live="polite"
            aria-atomic="false"
          >
            <table className="min-w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-600">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Etap
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Kandydaci
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Czas
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((row) => (
                  <FunnelTableRow
                    key={row.key}
                    row={row}
                    drexRejected={
                      row.key === "drex" && diagnosticMode ? drexRejected : []
                    }
                  />
                ))}
              </tbody>
            </table>
          </div>

          {totalMs != null ? (
            <p className="mt-2 text-sm text-slate-700" role="status">
              Razem {Math.round(totalMs)} ms / budżet {SEARCH_BUDGET_MS / 1000}{" "}
              s
              {budgetExceeded ? (
                <span className="text-amber-800">
                  {" "}
                  · przekroczono budżet czasu
                </span>
              ) : null}
            </p>
          ) : null}

          <p className="sr-only">
            {rows.map((row) => rowNarration(row)).join(". ")}
          </p>
        </section>
      ) : null}
    </div>
  );
}

function FunnelTableRow({
  row,
  drexRejected,
}: {
  row: ReturnType<typeof buildFunnelRows>[number];
  drexRejected: DrexRejectedItem[];
}) {
  const flow = formatCandidateFlow(row.candidatesIn, row.candidatesOut);
  const barMax = row.candidatesIn ?? row.candidatesOut ?? 0;
  const barValue = row.candidatesOut ?? 0;
  const barPct =
    barMax > 0 ? Math.max(4, Math.round((barValue / barMax) * 100)) : 0;

  return (
    <>
      <tr
        className={
          row.skipped
            ? "bg-slate-50 text-slate-500 line-through decoration-slate-400"
            : ""
        }
      >
        <th scope="row" className="px-3 py-2 font-medium text-slate-800">
          {row.label}
          {row.skipped && row.skipLabel ? (
            <span className="mt-0.5 block text-xs font-normal text-amber-800 no-underline">
              {row.skipLabel}
            </span>
          ) : null}
        </th>
        <td className="px-3 py-2 text-slate-700">
          <span>{flow}</span>
          {!row.skipped && barMax > 0 ? (
            <div
              className="mt-1 h-2 max-w-xs overflow-hidden rounded-full bg-slate-100"
              aria-hidden="true"
            >
              <div
                className="h-full rounded-full bg-emerald-600 motion-reduce:transition-none"
                style={{ width: `${barPct}%` }}
              />
            </div>
          ) : null}
        </td>
        <td className="px-3 py-2 text-slate-600">
          {formatElapsed(row.elapsedMs)}
        </td>
      </tr>
      {drexRejected.length > 0 ? (
        <tr>
          <td colSpan={3} className="bg-slate-50 px-3 py-2">
            <details className="text-sm text-slate-700">
              <summary className="cursor-pointer font-medium text-slate-800">
                Odrzuceni na Drex Max ({drexRejected.length})
              </summary>
              <ul className="mt-2 space-y-1">
                {drexRejected.map((item) => (
                  <li key={item.chunk_id}>
                    <span className="font-medium">{item.source.label}</span>
                    {" · "}
                    P(tak) {item.p_yes.toFixed(2)} &lt; {DREX_P_YES_THRESHOLD}
                  </li>
                ))}
              </ul>
            </details>
          </td>
        </tr>
      ) : null}
    </>
  );
}
