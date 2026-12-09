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
});
