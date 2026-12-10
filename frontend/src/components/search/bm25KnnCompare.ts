import type { StagePos, TraceCandidate } from "../../api/types";

export type Bm25KnnCompareRow = {
  rank: number;
  bm25: TraceCandidate | null;
  knn: TraceCandidate | null;
  /** Pozycja chunka BM25 na liście kNN; null gdy brak. */
  bm25OtherRank: number | null;
  /** Pozycja chunka kNN na liście BM25; null gdy brak. */
  knnOtherRank: number | null;
  /** Ten sam chunk_id występuje w obu listach (w dowolnej pozycji). */
  bm25Shared: boolean;
  knnShared: boolean;
};

/** Wiersze 1..N do porównania side-by-side BM25 | kNN. */
export function buildBm25KnnCompareRows(
  bm25: TraceCandidate[],
  knn: TraceCandidate[],
): Bm25KnnCompareRow[] {
  const bm25ById = new Map(bm25.map((c) => [c.chunk_id, c]));
  const knnById = new Map(knn.map((c) => [c.chunk_id, c]));
  const n = Math.max(bm25.length, knn.length);
  const rows: Bm25KnnCompareRow[] = [];
  for (let i = 0; i < n; i += 1) {
    const b = bm25[i] ?? null;
    const k = knn[i] ?? null;
    rows.push({
      rank: i + 1,
      bm25: b,
      knn: k,
      bm25OtherRank: b ? (knnById.get(b.chunk_id)?.rank ?? null) : null,
      knnOtherRank: k ? (bm25ById.get(k.chunk_id)?.rank ?? null) : null,
      bm25Shared: b != null && knnById.has(b.chunk_id),
      knnShared: k != null && bm25ById.has(k.chunk_id),
    });
  }
  return rows;
}

/** Sort malejąco po score; przy remisie niższy rank z API. */
export function sortTraceByScoreDesc(rows: TraceCandidate[]): TraceCandidate[] {
  return [...rows].sort((a, b) => {
    if (b.score !== a.score) return b.score - a.score;
    return a.rank - b.rank;
  });
}

/** 1-based rank → etykieta; brak na liście (poza top) → „—”. */
export function formatSourceRank(rank: number | null | undefined): string {
  return rank == null ? "—" : String(rank);
}

/** Wkład RRF z jednej listy: 1/(k+rank), k=60 jak w backendzie. */
export function rrfListContribution(
  rank: number | null | undefined,
): string | null {
  if (rank == null) return null;
  return (1 / (60 + rank)).toFixed(4);
}

/** Mapa chunk_id → kandydat RRF (pozycje źródłowe + rank po fuzji). */
export function rrfByChunkId(
  rrf: TraceCandidate[],
): Map<string, TraceCandidate> {
  return new Map(rrf.map((c) => [c.chunk_id, c]));
}

export type StageRankMarks = {
  bm25Rank: number | null;
  knnRank: number | null;
  rrfRank: number | null;
};

function rankOf(pos?: StagePos | null): number | null {
  return pos?.rank ?? null;
}

/**
 * Pozycje przed fuzją (#BM25/#kNN) i po RRF.
 * Gdy podano `rrfById`, #RRF pochodzi wyłącznie z fuzji (brak → „—”);
 * bez mapy (rzadkie) — `row.rank`.
 */
export function resolveStageRanks(
  chunkId: string,
  row: Pick<TraceCandidate, "bm25" | "knn" | "rank"> | null | undefined,
  rrfById?: Map<string, TraceCandidate>,
): StageRankMarks {
  const fromRrf = rrfById?.get(chunkId);
  return {
    bm25Rank: rankOf(row?.bm25) ?? rankOf(fromRrf?.bm25),
    knnRank: rankOf(row?.knn) ?? rankOf(fromRrf?.knn),
    rrfRank: fromRrf?.rank ?? (rrfById == null ? (row?.rank ?? null) : null),
  };
}
