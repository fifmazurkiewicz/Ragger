import { describe, expect, it } from "vitest";
import { estimateLabPlan, planLabConfigs } from "./labPlan";

describe("lab plan", () => {
  it("defaults to nine one-at-a-time configs with baseline first", () => {
    const configs = planLabConfigs();
    expect(configs).toHaveLength(9);
    expect(configs[0]).toEqual({ chunk_max_chars: 1500, top_k: 5 });
    expect(
      new Set(
        configs.filter((c) => c.top_k === 5).map((c) => c.chunk_max_chars),
      ),
    ).toEqual(new Set([600, 1000, 1500, 2200]));
    expect(
      new Set(
        configs.filter((c) => c.chunk_max_chars === 1500).map((c) => c.top_k),
      ),
    ).toEqual(new Set([1, 3, 5, 8, 12, 20]));
  });

  it("estimates retrieval cost with the runner formula", () => {
    const plan = estimateLabPlan({
      nConfigs: 9,
      nCases: 94,
      repeats: 1,
      phase: "retrieval",
      unitCostUsd: 0.002,
    });
    // calls = 9 * (1 + 94 * 1) = 855; 855 * 0.002 = 1.71
    expect(plan.calls).toBe(855);
    expect(plan.estimatedUsd).toBe(1.71);
  });

  it("leaves cost unknown without a unit price", () => {
    const plan = estimateLabPlan({
      nConfigs: 9,
      nCases: 94,
      repeats: 1,
      phase: "retrieval",
      unitCostUsd: null,
    });
    expect(plan.estimatedUsd).toBeNull();
  });
});
