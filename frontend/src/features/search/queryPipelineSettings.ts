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
  /** Phase J (D-126): opt-in agent steps, off by default. */
  agent: { search_loop: boolean; verify_grounding: boolean };
};

export const DEFAULT_QUERY_PIPELINE: QueryPipelineSettings = {
  stages: { bm25: true, knn: true, drex: true, rerank: true },
  decider: "gemini_decisions",
  gemini_model: "google/gemini-decision-1",
  agent: { search_loop: false, verify_grounding: false },
};

export const QUERY_PIPELINE_STORAGE_KEY = "ragger.queryPipeline.v1";

export function isPipelineValid(settings: QueryPipelineSettings): boolean {
  return settings.stages.bm25 || settings.stages.knn;
}

/** Body fragment for /v1/search and /v1/answer. */
export function toApiPipeline(settings: QueryPipelineSettings) {
  // stages.drex = włączony etap decyzji — synchronicznie z decider (jedno źródło prawdy).
  const stages = {
    ...settings.stages,
    drex: settings.decider !== "none",
  };
  return {
    stages,
    decider: settings.decider,
    ...(settings.decider === "gemini_decisions"
      ? { gemini_model: settings.gemini_model }
      : {}),
    // Omitted when off, so the default request body is unchanged.
    ...(settings.agent.search_loop || settings.agent.verify_grounding
      ? { agent: { ...settings.agent } }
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
        agent: { ...DEFAULT_QUERY_PIPELINE.agent },
      };
    const parsed = JSON.parse(raw) as Partial<QueryPipelineSettings>;
    const decider: PipelineDecider =
      parsed.decider === "gemini_decisions" ||
      parsed.decider === "none" ||
      parsed.decider === "drex_max"
        ? parsed.decider
        : "drex_max";
    const stages = {
      bm25: parsed.stages?.bm25 ?? true,
      knn: parsed.stages?.knn ?? true,
      drex: decider !== "none",
      rerank: parsed.stages?.rerank ?? true,
    };
    const gemini_model = GEMINI_DECISION_MODELS.includes(
      parsed.gemini_model as GeminiDecisionModel,
    )
      ? (parsed.gemini_model as GeminiDecisionModel)
      : DEFAULT_QUERY_PIPELINE.gemini_model;
    const agent = {
      search_loop: parsed.agent?.search_loop === true,
      verify_grounding: parsed.agent?.verify_grounding === true,
    };
    return { stages, decider, gemini_model, agent };
  } catch {
    return {
      ...DEFAULT_QUERY_PIPELINE,
      stages: { ...DEFAULT_QUERY_PIPELINE.stages },
      agent: { ...DEFAULT_QUERY_PIPELINE.agent },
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
