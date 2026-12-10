import type {
  DrexRejectedItem,
  SearchTrace,
  StagePos,
  TraceCandidate,
} from "../../api/types";
import type { PipelineDecider } from "../../features/search/queryPipelineSettings";
import { PersistentDetails } from "../ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../ui/detailsStorage";
import {
  buildBm25KnnCompareRows,
  formatSourceRank,
  rrfByChunkId,
  rrfListContribution,
  sortTraceByScoreDesc,
} from "./bm25KnnCompare";
import { ChunkContentDisclosure } from "./ChunkContentDisclosure";

function formatScore(value: number): string {
  return value < 1 ? value.toFixed(3) : value.toFixed(1);
}

function SourceRankCell({
  pos,
  showContribution,
}: {
  pos?: StagePos | null;
  showContribution?: boolean;
}) {
  const rank = pos?.rank;
  const contrib = showContribution ? rrfListContribution(rank) : null;
  return (
    <td className="px-2 py-1 tabular-nums text-slate-700">
      <span>{formatSourceRank(rank)}</span>
      {contrib != null ? (
        <span className="mt-0.5 block text-[10px] font-normal normal-case text-slate-400">
          +{contrib}
        </span>
      ) : null}
    </td>
  );
}

function ScoreSortedTable({
  label,
  rows,
  showPYes,
  showSourceRanks,
  showRrfRank,
  rrfById,
}: {
  label: string;
  rows: TraceCandidate[];
  showPYes?: boolean;
  /** Kolumny #BM25 / #kNN (z wiersza lub z mapy RRF). */
  showSourceRanks?: boolean;
  /** Kolumna #RRF — pozycja po fuzji. */
  showRrfRank?: boolean;
  /** Lookup po chunk_id z trace.rrf (Drex / Cohere / Gemini). */
  rrfById?: Map<string, TraceCandidate>;
}) {
  const sorted = sortTraceByScoreDesc(rows);
  if (!sorted.length) {
    return (
      <p className="text-xs text-slate-500">
        {label}: brak kandydatów na tym etapie.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto rounded border border-slate-200 bg-white">
      <table className="min-w-full text-left text-xs">
        <caption className="sr-only">
          Kandydaci etapu {label}, posortowani malejąco po score
        </caption>
        <thead className="bg-slate-50 text-[10px] uppercase text-slate-600">
          <tr>
            <th scope="col" className="px-2 py-1 font-medium">
              #
            </th>
            <th scope="col" className="px-2 py-1 font-medium">
              chunk
            </th>
            {showSourceRanks ? (
              <>
                <th scope="col" className="px-2 py-1 font-medium">
                  #BM25
                </th>
                <th scope="col" className="px-2 py-1 font-medium">
                  #kNN
                </th>
              </>
            ) : null}
            {showRrfRank ? (
              <th scope="col" className="px-2 py-1 font-medium">
                #RRF
              </th>
            ) : null}
            {showPYes ? (
              <th scope="col" className="px-2 py-1 font-medium">
                P(tak)
              </th>
            ) : null}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row, index) => {
            const fromRrf = rrfById?.get(row.chunk_id);
            const bm25 = row.bm25 ?? fromRrf?.bm25;
            const knn = row.knn ?? fromRrf?.knn;
            return (
              <tr
                key={`${label}-${row.chunk_id}-${row.rank}`}
                className="border-t border-slate-100 align-top"
              >
                <td className="px-2 py-1 tabular-nums">{index + 1}</td>
                <td className="px-2 py-1">
                  <ChunkContentDisclosure
                    chunkId={row.chunk_id}
                    scoreLabel={formatScore(row.score)}
                  />
                </td>
                {showSourceRanks ? (
                  <>
                    <SourceRankCell
                      pos={bm25}
                      showContribution={!showRrfRank}
                    />
                    <SourceRankCell
                      pos={knn}
                      showContribution={!showRrfRank}
                    />
                  </>
                ) : null}
                {showRrfRank ? (
                  <td className="px-2 py-1 tabular-nums text-slate-700">
                    {formatSourceRank(fromRrf?.rank)}
                  </td>
                ) : null}
                {showPYes ? (
                  <td className="px-2 py-1 tabular-nums">
                    {row.p_yes != null ? row.p_yes.toFixed(2) : "—"}
                  </td>
                ) : null}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Bm25KnnCompareTable({
  bm25,
  knn,
}: {
  bm25: TraceCandidate[];
  knn: TraceCandidate[];
}) {
  const rows = buildBm25KnnCompareRows(bm25, knn);
  if (!rows.length) {
    return (
      <p className="text-xs text-slate-500">Brak kandydatów BM25 / kNN.</p>
    );
  }
  return (
    <div className="overflow-x-auto rounded border border-slate-200 bg-white">
      <table className="min-w-full text-left text-xs">
        <caption className="sr-only">
          Porównanie rankingów BM25 i kNN side-by-side
        </caption>
        <thead className="bg-slate-50 text-[10px] uppercase text-slate-600">
          <tr>
            <th scope="col" className="px-2 py-1 font-medium">
              #
            </th>
            <th scope="col" className="px-2 py-1 font-medium">
              BM25
            </th>
            <th scope="col" className="px-2 py-1 font-medium">
              kNN
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={`cmp-${row.rank}`}
              className="border-t border-slate-100 align-top"
            >
              <td className="px-2 py-1 tabular-nums">{row.rank}</td>
              <td className="px-2 py-1">
                {row.bm25 ? (
                  <ChunkContentDisclosure
                    chunkId={row.bm25.chunk_id}
                    scoreLabel={formatScore(row.bm25.score)}
                    shared={row.bm25Shared}
                    otherRank={row.bm25OtherRank}
                  />
                ) : (
                  <span className="text-slate-400">—</span>
                )}
              </td>
              <td className="px-2 py-1">
                {row.knn ? (
                  <ChunkContentDisclosure
                    chunkId={row.knn.chunk_id}
                    scoreLabel={formatScore(row.knn.score)}
                    shared={row.knnShared}
                    otherRank={row.knnOtherRank}
                  />
                ) : (
                  <span className="text-slate-400">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DrexRejectedTable({
  items,
  heading = "Odrzuceni na etapie decyzji",
}: {
  items: DrexRejectedItem[];
  heading?: string;
}) {
  const sorted = [...items].sort((a, b) => b.p_yes - a.p_yes);
  if (!sorted.length) return null;
  return (
    <div className="mt-2 space-y-1">
      <p className="text-xs font-medium text-slate-700">
        {heading} ({sorted.length})
      </p>
      <div className="overflow-x-auto rounded border border-amber-200 bg-amber-50/40">
        <table className="min-w-full text-left text-xs">
          <caption className="sr-only">
            Chunki odrzucone na etapie decyzji, malejąco po P(tak)
          </caption>
          <thead className="bg-amber-50 text-[10px] uppercase text-amber-900">
            <tr>
              <th scope="col" className="px-2 py-1 font-medium">
                chunk
              </th>
              <th scope="col" className="px-2 py-1 font-medium">
                P(tak)
              </th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((item) => (
              <tr
                key={`rej-${item.chunk_id}`}
                className="border-t border-amber-100 align-top"
              >
                <td className="px-2 py-1">
                  <ChunkContentDisclosure
                    chunkId={item.chunk_id}
                    scoreLabel={item.source.label}
                  />
                </td>
                <td className="px-2 py-1 tabular-nums">
                  {item.p_yes.toFixed(2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function SearchStageTrace({
  trace,
  drexRejected = [],
  decider = "drex_max",
}: {
  trace: SearchTrace;
  drexRejected?: DrexRejectedItem[];
  decider?: PipelineDecider;
}) {
  const rrf = trace.rrf ?? [];
  const drex = trace.drex ?? [];
  const gemini = trace.gemini_decisions ?? [];
  const rerank = trace.rerank ?? [];
  const rrfLookup = rrfByChunkId(rrf);
  const rejectionHeading =
    decider === "gemini_decisions"
      ? "Odrzuceni na etapie decyzji (Gemini)"
      : "Odrzuceni na etapie decyzji";

  return (
    <section
      aria-labelledby="search-stage-trace-heading"
      className="mt-4 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3"
    >
      <h3
        id="search-stage-trace-heading"
        className="text-sm font-medium text-slate-900"
      >
        IDX-07 · kandydaci po etapie (debug)
      </h3>
      <p className="text-xs text-slate-600">
        Pole <code className="text-[11px]">trace</code> z{" "}
        <code className="text-[11px]">?debug=true</code> — tylko ID, rank i
        score; treść chunka ładuje się osobno (
        <code className="text-[11px]">GET /v1/chunks/&#123;id&#125;</code>,
        D-122).
      </p>
      {trace.drex_skipped ? (
        <p className="text-xs text-amber-900" role="status">
          Drex pominięty (tryb awaryjny).
        </p>
      ) : null}
      {trace.gemini_decisions_skipped ? (
        <p className="text-xs text-amber-900" role="status">
          Gemini decisions pominięty (tryb awaryjny).
        </p>
      ) : null}
      {trace.rerank_skipped ? (
        <p className="text-xs text-amber-900" role="status">
          Cohere rerank pominięty (fallback RRF).
        </p>
      ) : null}

      <PersistentDetails
        storageKey={DETAILS_STORAGE_KEYS.searchStage("bm25_knn")}
        className="rounded border border-slate-200 bg-white px-2 py-0.5"
        summary={
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            BM25 ‖ kNN
            <span className="ml-1 font-normal normal-case text-slate-500">
              ({Math.max(trace.bm25.length, trace.knn.length)})
            </span>
          </span>
        }
      >
        <Bm25KnnCompareTable bm25={trace.bm25} knn={trace.knn} />
      </PersistentDetails>

      <PersistentDetails
        storageKey={DETAILS_STORAGE_KEYS.searchStage("rrf")}
        className="rounded border border-slate-200 bg-white px-2 py-0.5"
        summary={
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            RRF
            <span className="ml-1 font-normal normal-case text-slate-500">
              ({rrf.length})
            </span>
          </span>
        }
      >
        <ScoreSortedTable label="RRF" rows={rrf} showSourceRanks />
      </PersistentDetails>

      {!trace.drex_skipped && drex.length > 0 ? (
        <PersistentDetails
          storageKey={DETAILS_STORAGE_KEYS.searchStage("drex")}
          className="rounded border border-slate-200 bg-white px-2 py-0.5"
          summary={
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              Drex Max
              <span className="ml-1 font-normal normal-case text-slate-500">
                ({drex.length})
              </span>
            </span>
          }
        >
          <ScoreSortedTable
            label="Drex Max"
            rows={drex}
            showPYes
            showSourceRanks
            showRrfRank
            rrfById={rrfLookup}
          />
          <DrexRejectedTable
            items={drexRejected}
            heading={rejectionHeading}
          />
        </PersistentDetails>
      ) : null}

      {!trace.gemini_decisions_skipped && gemini.length > 0 ? (
        <PersistentDetails
          storageKey={DETAILS_STORAGE_KEYS.searchStage("gemini_decisions")}
          className="rounded border border-slate-200 bg-white px-2 py-0.5"
          summary={
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              Gemini decisions
              <span className="ml-1 font-normal normal-case text-slate-500">
                ({gemini.length})
              </span>
            </span>
          }
        >
          <ScoreSortedTable
            label="Gemini decisions"
            rows={gemini}
            showPYes
            showSourceRanks
            showRrfRank
            rrfById={rrfLookup}
          />
          <DrexRejectedTable
            items={drexRejected}
            heading={rejectionHeading}
          />
        </PersistentDetails>
      ) : null}

      {!trace.rerank_skipped && rerank.length > 0 ? (
        <PersistentDetails
          storageKey={DETAILS_STORAGE_KEYS.searchStage("rerank")}
          className="rounded border border-slate-200 bg-white px-2 py-0.5"
          summary={
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              Cohere rerank
              <span className="ml-1 font-normal normal-case text-slate-500">
                ({rerank.length})
              </span>
            </span>
          }
        >
          <ScoreSortedTable
            label="Cohere rerank"
            rows={rerank}
            showSourceRanks
            showRrfRank
            rrfById={rrfLookup}
          />
        </PersistentDetails>
      ) : null}
    </section>
  );
}
