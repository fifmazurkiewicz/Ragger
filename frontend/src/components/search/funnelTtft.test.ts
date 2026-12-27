import { describe, expect, it } from "vitest";
import { buildFunnelRows, funnelRowsSumMs, rowNarration } from "./funnelUtils";

describe("first token sub-metric (D-151)", () => {
  const timings = { rewrite: 900, rewrite_ttft: 640, bm25_knn: 40, rrf: 1 };

  it("annotates the rewrite row without adding to the stage sum", () => {
    const rows = buildFunnelRows([], timings, []);
    const rewrite = rows.find((r) => r.key === "rewrite")!;
    expect(rewrite.detail).toBe("pierwszy token: 640 ms");
    expect(rowNarration(rewrite)).toContain("pierwszy token: 640 ms");
    expect(funnelRowsSumMs(rows, timings)).toBe(941);
  });

  it("says nothing when the model did not stream", () => {
    const rows = buildFunnelRows([], { rewrite: 900 }, []);
    expect(rows.find((r) => r.key === "rewrite")!.detail).toBeUndefined();
  });
});
