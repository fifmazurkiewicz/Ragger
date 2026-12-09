/** Per-query funnel settings (D-123); persisted in localStorage. */

export const GEMINI_DECISION_MODELS = [
  "google/gemini-decision-1",
  "liquid/d1.2",
  "cloudflare/clef-flash",
] as const;

export type GeminiDecisionModel = (typeof GEMINI_DECISION_MODELS)[number];

export type PipelineDecider = "drex_max" | "gemini_decisions" | "none";

export type QueryPipelineSettings = {
  stages: {
    bm25: boolean;
    knn: boolean;
    drex: boolean;
    rerank: boolean;
  };
  decider: PipelineDecider;
  gemini_model: GeminiDecisionModel;
};

export const DEFAULT_QUERY_PIPELINE: QueryPipelineSettings = {
  stages: { bm25: true, knn: true, drex: true, rerank: true },
  decider: "drex_max",
  gemini_model: "google/gemini-decision-1",
};

export const QUERY_PIPELINE_STORAGE_KEY = "ragger.queryPipeline.v1";

export function isPipelineValid(settings: QueryPipelineSettings): boolean {
  return settings.stages.bm25 || settings.stages.knn;
}

/** Body fragment for /v1/search and /v1/answer. */
export function toApiPipeline(settings: QueryPipelineSettings) {
  return {
    stages: { ...settings.stages },
    decider: settings.decider,
    ...(settings.decider === "gemini_decisions"
      ? { gemini_model: settings.gemini_model }
      : {}),
  };
}

export function readQueryPipelineSettings(): QueryPipelineSettings {
  try {
    const raw = localStorage.getItem(QUERY_PIPELINE_STORAGE_KEY);
    if (!raw)
      return {
        ...DEFAULT_QUERY_PIPELINE,
        stages: { ...DEFAULT_QUERY_PIPELINE.stages },
      };
    const parsed = JSON.parse(raw) as Partial<QueryPipelineSettings>;
    const stages = {
      bm25: parsed.stages?.bm25 ?? true,
      knn: parsed.stages?.knn ?? true,
      drex: parsed.stages?.drex ?? true,
      rerank: parsed.stages?.rerank ?? true,
    };
    const decider: PipelineDecider =
      parsed.decider === "gemini_decisions" ||
      parsed.decider === "none" ||
      parsed.decider === "drex_max"
        ? parsed.decider
        : "drex_max";
    const gemini_model = GEMINI_DECISION_MODELS.includes(
      parsed.gemini_model as GeminiDecisionModel,
    )
      ? (parsed.gemini_model as GeminiDecisionModel)
      : DEFAULT_QUERY_PIPELINE.gemini_model;
    return { stages, decider, gemini_model };
  } catch {
    return {
      ...DEFAULT_QUERY_PIPELINE,
      stages: { ...DEFAULT_QUERY_PIPELINE.stages },
    };
  }
}

export function saveQueryPipelineSettings(
  settings: QueryPipelineSettings,
): void {
  try {
    localStorage.setItem(QUERY_PIPELINE_STORAGE_KEY, JSON.stringify(settings));
  } catch {
    /* private mode / quota */
  }
}
