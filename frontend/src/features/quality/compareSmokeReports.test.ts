import { describe, expect, it } from "vitest";
import { compareSmokeReports } from "./compareSmokeReports";
import type { SmokeReport } from "./smokeReportTypes";

function syntheticReport(): SmokeReport {
  const stages = ["bm25", "knn", "rrf"] as const;
  return {
    run_id: "synthetic",
    golden_version: "golden-smoke-1pct",
    case_count: 1,
    evaluated_count: 1,
    skipped_abstain: 0,
    config: { top_k: 30 },
    metrics: Object.fromEntries(
      stages.map((stage) => [stage, { "hit@1": 1, "recall@1": 1 }]),
    ) as SmokeReport["metrics"],
    per_case: [
      {
        case_id: "smoke-case",
        stages: Object.fromEntries(
          stages.map((stage) => [
            stage,
            { hit_at: { "1": true }, recall_at: { "1": 1 } },
          ]),
        ) as SmokeReport["per_case"][0]["stages"],
      },
    ],
  };
}

describe("compareSmokeReports", () => {
  it("PASS for identical smoke reports", () => {
    const baseline = syntheticReport();
    const result = compareSmokeReports(baseline, structuredClone(baseline));
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.verdict).toBe("PASS");
    expect(result.affected).toHaveLength(0);
  });

  it("REGRESSION when aggregate metric drops", () => {
    const baseline = syntheticReport();
    const current = structuredClone(baseline);
    current.metrics.rrf["hit@1"] = 0;
    current.per_case[0]!.stages.rrf.hit_at["1"] = false;
    const result = compareSmokeReports(baseline, current);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.verdict).toBe("REGRESSION");
    expect(result.affected.some((line) => line.includes("rrf"))).toBe(true);
  });

  it("rejects non-smoke golden", () => {
    const baseline = syntheticReport();
    const other = { ...structuredClone(baseline), golden_version: "golden-v1" };
    expect(compareSmokeReports(baseline, other as SmokeReport).ok).toBe(false);
  });
});
