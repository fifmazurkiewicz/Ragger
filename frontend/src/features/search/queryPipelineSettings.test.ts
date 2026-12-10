import { afterEach, describe, expect, it } from "vitest";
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
        stages: { bm25: false, knn: false, drex: true, rerank: true },
      }),
    ).toBe(false);
  });

  it("persists and restores settings", () => {
    const next = {
      ...DEFAULT_QUERY_PIPELINE,
      decider: "gemini_decisions" as const,
      gemini_model: "liquid/d1.2" as const,
    };
    saveQueryPipelineSettings(next);
    expect(localStorage.getItem(QUERY_PIPELINE_STORAGE_KEY)).toContain(
      "gemini_decisions",
    );
    expect(readQueryPipelineSettings()).toEqual(next);
  });

  it("toApiPipeline omits gemini_model unless gemini_decisions", () => {
    expect(toApiPipeline(DEFAULT_QUERY_PIPELINE)).toEqual({
      stages: DEFAULT_QUERY_PIPELINE.stages,
      decider: "drex_max",
    });
    expect(
      toApiPipeline({
        ...DEFAULT_QUERY_PIPELINE,
        decider: "gemini_decisions",
      }),
    ).toEqual({
      stages: DEFAULT_QUERY_PIPELINE.stages,
      decider: "gemini_decisions",
      gemini_model: "google/gemini-decision-1",
    });
  });

  it("toApiPipeline syncs stages.drex with decider (single source of truth)", () => {
    expect(
      toApiPipeline({
        ...DEFAULT_QUERY_PIPELINE,
        decider: "gemini_decisions",
        stages: { bm25: true, knn: true, drex: false, rerank: true },
      }).stages.drex,
    ).toBe(true);
    expect(
      toApiPipeline({
        ...DEFAULT_QUERY_PIPELINE,
        decider: "none",
        stages: { bm25: true, knn: true, drex: true, rerank: true },
      }).stages.drex,
    ).toBe(false);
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
