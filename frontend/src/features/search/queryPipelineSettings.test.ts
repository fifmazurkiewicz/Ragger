import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  DEFAULT_QUERY_PIPELINE,
  QUERY_PIPELINE_STORAGE_KEY,
  isPipelineValid,
  readQueryPipelineSettings,
  saveQueryPipelineSettings,
  toApiPipeline,
} from "./queryPipelineSettings";

afterEach(() => {
  localStorage.clear();
});

describe("queryPipelineSettings", () => {
  it("requires bm25 or knn", () => {
    expect(isPipelineValid(DEFAULT_QUERY_PIPELINE)).toBe(true);
    expect(
      isPipelineValid({
        ...DEFAULT_QUERY_PIPELINE,
        stages: { bm25: false, knn: false, rerank: true },
      }),
    ).toBe(false);
  });

  it("persists and restores settings", () => {
    const next = {
      ...DEFAULT_QUERY_PIPELINE,
      decider: "none" as const,
    };
    saveQueryPipelineSettings(next);
    expect(localStorage.getItem(QUERY_PIPELINE_STORAGE_KEY)).toContain("none");
    expect(readQueryPipelineSettings()).toEqual(next);
  });

  it("sends only the stages and the on/off decider", () => {
    expect(toApiPipeline(DEFAULT_QUERY_PIPELINE)).toEqual({
      stages: { bm25: true, knn: true, rerank: true },
      decider: "gemini_decisions",
    });
  });

  it("moves a saved drex_max configuration to Gemini Decisions", () => {
    localStorage.setItem(
      QUERY_PIPELINE_STORAGE_KEY,
      JSON.stringify({
        stages: { bm25: true, knn: true, drex: true, rerank: false },
        decider: "gemini_decisions",
        gemini_model: "liquid/d1.2",
      }),
    );
    expect(toApiPipeline(readQueryPipelineSettings())).toEqual({
      stages: { bm25: true, knn: true, rerank: false },
      decider: "gemini_decisions",
    });
  });
});

describe("agent flags (AG-02/AG-03)", () => {
  it("are off by default and absent from the request body", () => {
    expect(readQueryPipelineSettings().agent).toEqual({
      search_loop: false,
      verify_grounding: false,
    });
    expect(toApiPipeline(DEFAULT_QUERY_PIPELINE)).not.toHaveProperty("agent");
  });

  it("are sent under pipeline.agent once switched on and survive reload", () => {
    const on = {
      ...DEFAULT_QUERY_PIPELINE,
      agent: { search_loop: true, verify_grounding: false },
    };
    expect(toApiPipeline(on).agent).toEqual(on.agent);
    saveQueryPipelineSettings(on);
    expect(readQueryPipelineSettings().agent.search_loop).toBe(true);
  });
});

describe("decisionThreshold (D-141)", () => {
  beforeEach(() => localStorage.clear());

  it("defaults to 0.75 for settings saved before the field existed", () => {
    localStorage.setItem(
      QUERY_PIPELINE_STORAGE_KEY,
      JSON.stringify({
        stages: { bm25: true, knn: true, rerank: true },
        decider: "gemini_decisions",
      }),
    );
    expect(readQueryPipelineSettings().decisionThreshold).toBe(0.75);
  });

  it("keeps a saved threshold and drops a corrupt one", () => {
    const save = (v: unknown) =>
      localStorage.setItem(
        QUERY_PIPELINE_STORAGE_KEY,
        JSON.stringify({ decisionThreshold: v }),
      );
    save(0.6);
    expect(readQueryPipelineSettings().decisionThreshold).toBe(0.6);
    save(7);
    expect(readQueryPipelineSettings().decisionThreshold).toBe(0.75);
    save("0.6");
    expect(readQueryPipelineSettings().decisionThreshold).toBe(0.75);
  });

  it("sends decision_threshold only when it differs from the default", () => {
    expect(toApiPipeline(DEFAULT_QUERY_PIPELINE)).not.toHaveProperty(
      "decision_threshold",
    );
    expect(
      toApiPipeline({ ...DEFAULT_QUERY_PIPELINE, decisionThreshold: 0.9 }),
    ).toMatchObject({ decision_threshold: 0.9 });
  });

  it("is invalid outside 0–1 only while the decider is on", () => {
    const bad = { ...DEFAULT_QUERY_PIPELINE, decisionThreshold: NaN };
    expect(isPipelineValid(bad)).toBe(false);
    expect(isPipelineValid({ ...bad, decider: "none" })).toBe(true);
  });
});
