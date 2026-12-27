import type { DecisionRejectedItem, StageEvent } from "../../api/types";
import type { DecisionFunnelContext } from "./funnelUtils";
import { PersistentDetails } from "../ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../ui/detailsStorage";
import {
  DECISION_P_YES_THRESHOLD,
  SEARCH_BUDGET_MS,
  buildFunnelRows,
  decisionSkipNotes,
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
  decisionRejected: DecisionRejectedItem[];
  diagnosticMode: boolean;
  /** Ustawienia lejka — zawsze wiersz etapu decyzji z właściwą etykietą. */
  decision?: DecisionFunnelContext | null;
};

export function SearchFunnel({
  stageEvents,
  timingsMs,
  degraded,
  degradedLabels,
  decisionRejected,
  diagnosticMode,
  decision = null,
}: SearchFunnelProps) {
  if (stageEvents.length === 0 && degraded.length === 0) return null;

  const totalMs = typeof timingsMs.total === "number" ? timingsMs.total : null;
  const skipNotes = decisionSkipNotes(stageEvents);
  const rows = buildFunnelRows(stageEvents, timingsMs, degraded, decision);
  const summary = funnelSummaryLine(rows, totalMs, degraded, degradedLabels);
  const budgetExceeded = totalMs != null && totalMs > SEARCH_BUDGET_MS;
  const usedThreshold =
    stageEvents.find((e) => e.stage === "gemini_decisions")?.threshold ??
    DECISION_P_YES_THRESHOLD;
  const rejectionLabel = "Odrzuceni na etapie decyzji (Gemini)";

  return (
    <div className="mt-4 space-y-3">
      {degraded.length > 0 ? (
        <div
          role="status"
          className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900"
        >
          <span className="font-medium">Tryb awaryjny rankingu: </span>
          {degraded.map((d) => degradedLabels[d] ?? d).join(" · ")}
          {skipNotes.map((note) => (
            <span key={note} className="block text-xs text-amber-800">
              {note}
            </span>
          ))}
        </div>
      ) : null}

      <PersistentDetails
        storageKey={DETAILS_STORAGE_KEYS.searchFunnel}
        className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1"
        summary={<span className="font-medium text-slate-800">{summary}</span>}
      >
        <section aria-labelledby="search-funnel-heading">
          <h3
            id="search-funnel-heading"
            className="text-sm font-medium text-slate-800"
          >
            Lejek wyszukiwania
          </h3>
          <div
            className="mt-2 overflow-x-auto rounded-lg border border-slate-200 bg-white"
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
                    rejectionLabel={rejectionLabel}
                    threshold={usedThreshold}
                    decisionRejected={
                      row.key === "gemini_decisions" && diagnosticMode
                        ? decisionRejected
                        : []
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
      </PersistentDetails>
    </div>
  );
}

function FunnelTableRow({
  row,
  decisionRejected,
  rejectionLabel,
  threshold,
}: {
  row: ReturnType<typeof buildFunnelRows>[number];
  decisionRejected: DecisionRejectedItem[];
  rejectionLabel: string;
  threshold: number;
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
          {row.detail ? (
            <span className="mt-0.5 block text-xs font-normal text-slate-600">
              {row.detail}
            </span>
          ) : null}
          {row.note ? (
            <span className="mt-0.5 block text-xs font-normal text-amber-800 no-underline">
              {row.note}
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
      {decisionRejected.length > 0 ? (
        <tr>
          <td colSpan={3} className="bg-slate-50 px-3 py-2">
            <details className="text-sm text-slate-700">
              <summary className="min-h-11 cursor-pointer font-medium text-slate-800">
                {rejectionLabel} ({decisionRejected.length})
              </summary>
              <ul className="mt-2 space-y-1">
                {decisionRejected.map((item) => (
                  <li key={item.chunk_id}>
                    <span className="font-medium">{item.source.label}</span>
                    {" · "}
                    P(tak) {item.p_yes.toFixed(2)} &lt; {threshold}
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
