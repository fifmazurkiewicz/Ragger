import { describe, expect, it } from "vitest";
import type { BenchReport } from "./benchReportTypes";
import { pickLatestSmokeReport } from "./selectSmokeReport";

function report(run_id: string, golden_version: string): BenchReport {
  return {
    run_id,
    generated_at: "2026-01-01T00:00:00Z",
    golden_version,
    case_count: 1,
    evaluated_count: 1,
    metrics: {
      bm25: { "hit@1": 0, "hit@5": 1, "hit@10": 1 },
      knn: { "hit@1": 0, "hit@5": 0, "hit@10": 1 },
      rrf: { "hit@1": 0, "hit@5": 1, "hit@10": 1 },
    },
  };
}

describe("pickLatestSmokeReport", () => {
  it("returns null without smoke golden", () => {
    expect(pickLatestSmokeReport([report("a", "golden-v1")])).toBeNull();
  });

  it("picks newest smoke run by run_id", () => {
    const chosen = pickLatestSmokeReport([
      report("20261129T100000Z", "golden-smoke-1pct"),
      report("20261129T232040Z", "golden-smoke-1pct"),
    ]);
    expect(chosen?.run_id).toBe("20261129T232040Z");
  });

  it("ignores qa08-baseline snapshot", () => {
    const chosen = pickLatestSmokeReport([
      report("qa08-baseline", "golden-smoke-1pct"),
      report("20261129T232040Z", "golden-smoke-1pct"),
    ]);
    expect(chosen?.run_id).toBe("20261129T232040Z");
  });
});
