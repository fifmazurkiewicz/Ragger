import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { parseExperimentRun } from "./experimentRun";
import { LAB_FIXTURE } from "./labFixture";

describe("parseExperimentRun", () => {
  it("accepts the documented example file", () => {
    const text = readFileSync(
      resolve(__dirname, "../../../../docs/eval/experiments-lab-example.json"),
      "utf8",
    );
    const parsed = parseExperimentRun(text);
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) return;
    expect(parsed.run.schema).toBe("experiment-run.v1");
  });

  it("accepts experiment-run.v1 and keeps run id", () => {
    const parsed = parseExperimentRun(JSON.stringify(LAB_FIXTURE));
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) return;
    expect(parsed.run.run_id).toBe("20261219T120000Z-ui");
    expect(parsed.run.configs).toHaveLength(3);
  });

  it("rejects unknown schema with a readable error", () => {
    const parsed = parseExperimentRun(
      JSON.stringify({ ...LAB_FIXTURE, schema: "experiment-run.v2" }),
    );
    expect(parsed.ok).toBe(false);
    if (parsed.ok) return;
    expect(parsed.error).toMatch(/experiment-run\.v2/);
    expect(parsed.error).toMatch(/nieznan/i);
  });

  it("rejects invalid JSON", () => {
    const parsed = parseExperimentRun("{nope");
    expect(parsed.ok).toBe(false);
    if (parsed.ok) return;
    expect(parsed.error).toMatch(/JSON/i);
  });

  it("rejects a v1 file whose configs lack summary metrics", () => {
    const parsed = parseExperimentRun(
      JSON.stringify({
        ...LAB_FIXTURE,
        configs: [{ config_id: "c1500-k5" }],
      }),
    );
    expect(parsed.ok).toBe(false);
    if (parsed.ok) return;
    expect(parsed.error).toMatch(/niekompletn/i);
  });
});
