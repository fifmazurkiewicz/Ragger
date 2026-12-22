import { expect, it } from "vitest";
import type { TraceCandidate } from "../../api/types";
import {
  buildBm25KnnCompareRows,
  formatSourceRank,
  rrfByChunkId,
  rrfListContribution,
  sortTraceByScoreDesc,
} from "./bm25KnnCompare";

function c(chunk_id: string, rank: number, score: number): TraceCandidate {
  return { chunk_id, rank, score };
}

it("marks shared chunks and other-list ranks side-by-side", () => {
  const bm25 = [c("a", 1, 3), c("b", 2, 2), c("c", 3, 1)];
  const knn = [c("b", 1, 0.9), c("a", 2, 0.8), c("d", 3, 0.7)];
  const rows = buildBm25KnnCompareRows(bm25, knn);
  expect(rows).toHaveLength(3);
  expect(rows[0]).toMatchObject({
    rank: 1,
    bm25: { chunk_id: "a" },
    knn: { chunk_id: "b" },
    bm25Shared: true,
    knnShared: true,
    bm25OtherRank: 2,
    knnOtherRank: 2,
  });
  expect(rows[1]).toMatchObject({
    bm25: { chunk_id: "b" },
    knn: { chunk_id: "a" },
    bm25OtherRank: 1,
    knnOtherRank: 1,
  });
  expect(rows[2]).toMatchObject({
    bm25: { chunk_id: "c" },
    knn: { chunk_id: "d" },
    bm25Shared: false,
    knnShared: false,
    bm25OtherRank: null,
    knnOtherRank: null,
  });
});

it("pads the shorter list with null cells", () => {
  const rows = buildBm25KnnCompareRows(
    [c("a", 1, 1)],
    [c("a", 1, 0.5), c("b", 2, 0.4)],
  );
  expect(rows).toHaveLength(2);
  expect(rows[1].bm25).toBeNull();
  expect(rows[1].knn?.chunk_id).toBe("b");
  expect(rows[1].knnShared).toBe(false);
});

it("sorts RRF/decision candidates by score descending", () => {
  const sorted = sortTraceByScoreDesc([
    c("low", 1, 0.01),
    c("high", 3, 0.05),
    c("mid", 2, 0.03),
  ]);
  expect(sorted.map((r) => r.chunk_id)).toEqual(["high", "mid", "low"]);
});

it("formats source ranks and RRF list contribution with k=60", () => {
  expect(formatSourceRank(1)).toBe("1");
  expect(formatSourceRank(null)).toBe("—");
  expect(formatSourceRank(undefined)).toBe("—");
  expect(rrfListContribution(1)).toBe((1 / 61).toFixed(4));
  expect(rrfListContribution(null)).toBeNull();
  expect(rrfByChunkId([c("a", 2, 0.1)]).get("a")?.rank).toBe(2);
});
