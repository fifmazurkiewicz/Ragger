import { describe, expect, it } from "vitest";
import { paretoFrontIds } from "./pareto";

describe("paretoFrontIds", () => {
  it("keeps configs that are not worse in both quality and p95", () => {
    const front = paretoFrontIds([
      { id: "fast-weak", quality: 0.5, p95: 200 },
      { id: "base", quality: 0.7, p95: 400 },
      { id: "slow-strong", quality: 0.82, p95: 520 },
      { id: "dominated", quality: 0.6, p95: 450 },
    ]);
    expect([...front].sort()).toEqual(["base", "fast-weak", "slow-strong"]);
  });
});
