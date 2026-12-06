import type { TraceCandidate } from "../../api/types";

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
