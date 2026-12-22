/** Per-query funnel settings (D-123); persisted in localStorage. */

export type PipelineDecider = "gemini_decisions" | "none";

export type QueryPipelineSettings = {
  stages: {
    bm25: boolean;
    knn: boolean;
    rerank: boolean;
  };
  decider: PipelineDecider;
  /** D-141: próg P(tak) filtra Gemini Decisions (0–1, krok 0.05). */
  decisionThreshold: number;
  /** Phase J (D-126): opt-in agent steps, off by default. */
  agent: { search_loop: boolean; verify_grounding: boolean };
};

export const DEFAULT_QUERY_PIPELINE: QueryPipelineSettings = {
  stages: { bm25: true, knn: true, rerank: true },
  decider: "gemini_decisions",
  decisionThreshold: 0.75,
  agent: { search_loop: false, verify_grounding: false },
};

export const DECISION_THRESHOLD_MIN = 0;
export const DECISION_THRESHOLD_MAX = 1;
export const DECISION_THRESHOLD_STEP = 0.05;

export function isThresholdValid(value: number): boolean {
  return (
    Number.isFinite(value) &&
    value >= DECISION_THRESHOLD_MIN &&
    value <= DECISION_THRESHOLD_MAX
  );
}

export const QUERY_PIPELINE_STORAGE_KEY = "ragger.queryPipeline.v1";

export function isPipelineValid(settings: QueryPipelineSettings): boolean {
  return (
    (settings.stages.bm25 || settings.stages.knn) &&
    (settings.decider === "none" ||
      isThresholdValid(settings.decisionThreshold))
  );
}

/** Body fragment for /v1/search and /v1/answer. */
export function toApiPipeline(settings: QueryPipelineSettings) {
  return {
    stages: { ...settings.stages },
    decider: settings.decider,
    // Omitted at the default, so the default request body is unchanged.
    ...(settings.decisionThreshold !== DEFAULT_QUERY_PIPELINE.decisionThreshold
      ? { decision_threshold: settings.decisionThreshold }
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
    // Saved `drex_max` choices (removed in D-140) move to Gemini Decisions.
    const decider: PipelineDecider =
      parsed.decider === "none" ? "none" : "gemini_decisions";
    const stages = {
      bm25: parsed.stages?.bm25 ?? true,
      knn: parsed.stages?.knn ?? true,
      rerank: parsed.stages?.rerank ?? true,
    };
    const agent = {
      search_loop: parsed.agent?.search_loop === true,
      verify_grounding: parsed.agent?.verify_grounding === true,
    };
    // Settings saved before D-141 have no threshold: 0.75.
    const decisionThreshold =
      isThresholdValid(Number(parsed.decisionThreshold)) &&
      typeof parsed.decisionThreshold === "number"
        ? parsed.decisionThreshold
        : DEFAULT_QUERY_PIPELINE.decisionThreshold;
    return { stages, decider, decisionThreshold, agent };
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
