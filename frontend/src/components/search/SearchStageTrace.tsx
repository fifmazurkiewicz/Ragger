import type { SearchTrace, TraceCandidate } from "../../api/types";
import { PersistentDetails } from "../ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../ui/detailsStorage";

const STAGE_SECTIONS: Array<{
  key: keyof Pick<SearchTrace, "bm25" | "knn" | "rrf" | "drex" | "rerank">;
  label: string;
}> = [
  { key: "bm25", label: "BM25" },
  { key: "knn", label: "kNN" },
  { key: "rrf", label: "RRF" },
  { key: "drex", label: "Drex Max" },
  { key: "rerank", label: "Cohere rerank" },
];

function formatScore(value: number): string {
  return value < 1 ? value.toFixed(3) : value.toFixed(1);
}

function CandidateTable({
  label,
  rows,
  showPYes,
}: {
  label: string;
  rows: TraceCandidate[];
  showPYes?: boolean;
}) {
  if (!rows.length) {
    return (
      <p className="text-xs text-slate-500">
        {label}: brak kandydatów na tym etapie.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto rounded border border-slate-200 bg-white">
      <table className="min-w-full text-left text-xs">
        <caption className="sr-only">Kandydaci etapu {label}</caption>
        <thead className="bg-slate-50 text-[10px] uppercase text-slate-600">
          <tr>
            <th className="px-2 py-1 font-medium">#</th>
            <th className="px-2 py-1 font-medium">chunk_id</th>
            <th className="px-2 py-1 font-medium">score</th>
            {showPYes ? (
              <th className="px-2 py-1 font-medium">P(tak)</th>
            ) : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={`${label}-${row.chunk_id}-${row.rank}`}
              className="border-t border-slate-100"
            >
              <td className="px-2 py-1 tabular-nums">{row.rank}</td>
              <td className="px-2 py-1 font-mono text-[11px]">
                {row.chunk_id}
              </td>
              <td className="px-2 py-1 tabular-nums">
                {formatScore(row.score)}
              </td>
              {showPYes ? (
                <td className="px-2 py-1 tabular-nums">
                  {row.p_yes != null ? row.p_yes.toFixed(2) : "—"}
                </td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SearchStageTrace({ trace }: { trace: SearchTrace }) {
  return (
    <section
      aria-labelledby="search-stage-trace-heading"
      className="mt-4 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3"
    >
      <h3
        id="search-stage-trace-heading"
        className="text-sm font-medium text-slate-900"
      >
        IDX-07 · kandydaci po etapie (debug JSON)
      </h3>
      <p className="text-xs text-slate-600">
        Pole <code className="text-[11px]">trace</code> z{" "}
        <code className="text-[11px]">?debug=true</code> — tylko ID, rank i
        score; bez treści fragmentów.
      </p>
      {trace.drex_skipped ? (
        <p className="text-xs text-amber-900" role="status">
          Drex pominięty (tryb awaryjny).
        </p>
      ) : null}
      {trace.rerank_skipped ? (
        <p className="text-xs text-amber-900" role="status">
          Cohere rerank pominięty (fallback RRF).
        </p>
      ) : null}
      <div className="space-y-2">
        {STAGE_SECTIONS.map(({ key, label }) => {
          const value = trace[key];
          if (key === "drex" && trace.drex_skipped) return null;
          if (key === "rerank" && trace.rerank_skipped) return null;
          if (value == null) return null;
          const rows = Array.isArray(value) ? value : [];
          return (
            <PersistentDetails
              key={key}
              storageKey={DETAILS_STORAGE_KEYS.searchStage(key)}
              className="rounded border border-slate-200 bg-white px-2 py-0.5"
              summary={
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                  {label}
                  <span className="ml-1 font-normal normal-case text-slate-500">
                    ({rows.length})
                  </span>
                </span>
              }
            >
              <CandidateTable
                label={label}
                rows={rows}
                showPYes={key === "drex"}
              />
            </PersistentDetails>
          );
        })}
      </div>
    </section>
  );
}
