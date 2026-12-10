import type { StageRankMarks } from "./bm25KnnCompare";
import { formatSourceRank, rrfListContribution } from "./bm25KnnCompare";

/** Nagłówki kolumn #BM25 / #kNN / #RRF — wspólne dla wszystkich etapów. */
export function StageRankHeaderCells({
  className = "px-2 py-1 font-medium",
}: {
  className?: string;
}) {
  return (
    <>
      <th scope="col" className={className}>
        #BM25
      </th>
      <th scope="col" className={className}>
        #kNN
      </th>
      <th scope="col" className={className}>
        #RRF
      </th>
    </>
  );
}

function RankCell({
  rank,
  showContribution,
  className = "px-2 py-1 tabular-nums text-slate-700",
}: {
  rank: number | null;
  showContribution?: boolean;
  className?: string;
}) {
  const contrib = showContribution ? rrfListContribution(rank) : null;
  return (
    <td className={className}>
      <span>{formatSourceRank(rank)}</span>
      {contrib != null ? (
        <span className="mt-0.5 block text-[10px] font-normal normal-case text-slate-400">
          +{contrib}
        </span>
      ) : null}
    </td>
  );
}

/** Komórki #BM25 / #kNN / #RRF — wspólne dla wszystkich etapów. */
export function StageRankCells({
  marks,
  showContribution = false,
  className,
}: {
  marks: StageRankMarks;
  /** Wkład 1/(60+rank) — tylko w sekcji RRF. */
  showContribution?: boolean;
  className?: string;
}) {
  return (
    <>
      <RankCell
        rank={marks.bm25Rank}
        showContribution={showContribution}
        className={className}
      />
      <RankCell
        rank={marks.knnRank}
        showContribution={showContribution}
        className={className}
      />
      <RankCell rank={marks.rrfRank} className={className} />
    </>
  );
}
