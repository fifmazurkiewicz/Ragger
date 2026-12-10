import { expect, it } from "vitest";
import type { TraceCandidate } from "../../api/types";
import { resolveStageRanks } from "./bm25KnnCompare";

function rrf(
  chunk_id: string,
  rank: number,
  bm25: number | null,
  knn: number | null,
): TraceCandidate {
  return {
    chunk_id,
    rank,
    score: 0.03,
    bm25: bm25 == null ? { rank: null, score: null } : { rank: bm25, score: 1 },
    knn: knn == null ? { rank: null, score: null } : { rank: knn, score: 0.9 },
  };
}

it("resolveStageRanks uses RRF map for #RRF and does not leak stage-local rank", () => {
  const byId = new Map([
    ["a", rrf("a", 2, 5, null)],
    ["b", rrf("b", 3, null, 1)],
  ]);
  expect(resolveStageRanks("a", null, byId)).toEqual({
    bm25Rank: 5,
    knnRank: null,
    rrfRank: 2,
  });
  expect(
    resolveStageRanks(
      "a",
      { rank: 9, bm25: { rank: 1, score: 2 }, knn: { rank: 4, score: 0.5 } },
      byId,
    ),
  ).toEqual({ bm25Rank: 1, knnRank: 4, rrfRank: 2 });
  // chunk poza RRF przy podanej mapie → #RRF „—”
  expect(
    resolveStageRanks(
      "missing",
      { rank: 7, bm25: undefined, knn: undefined },
      byId,
    ),
  ).toEqual({
    bm25Rank: null,
    knnRank: null,
    rrfRank: null,
  });
});
