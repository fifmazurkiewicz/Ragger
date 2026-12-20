export const EXPERIMENT_RUN_SCHEMA = "experiment-run.v1";

export type LabQuality = {
  hit_at_k: number;
  recall_at_k: number;
  mrr: number;
  ndcg_at_10: number;
  abstain_correct: number;
  answer_fact_hit?: number;
  citation_hit?: number;
  false_answer_rate?: number;
};

export type LabCase = {
  case_id: string;
  kind: string;
  hit: boolean;
  first_evidence_rank: number | null;
  recall: number;
  context_chars: number;
  latency_ms: number;
  degraded: string[];
  error_code: string | null;
  returned_chunk_ids: string[];
};

export type LabConfigResult = {
  config_id: string;
  params: { chunk_max_chars: number; top_k: number; pipeline: unknown };
  collection: string;
  ingest: {
    chunks_total: number;
    chars_p50: number;
    chars_p95: number;
    seconds: number;
  };
  summary: {
    n_cases: number;
    n_scored: number;
    n_abstain: number;
    n_errors: number;
    n_degraded: number;
    quality: LabQuality;
    context_chars_mean: number;
    latency_ms: { p50: number; p95: number };
    cost_usd: number;
  };
  by_kind: Record<
    string,
    { n: number; hit_at_k: number; latency_p50_ms: number }
  >;
  cases: LabCase[];
};

export type LabComparison = {
  config_id: string;
  vs: string;
  metric: string;
  delta: number;
  ci95: [number, number];
  n_pairs: number;
  reliable: boolean;
};

export type ExperimentRun = {
  schema: typeof EXPERIMENT_RUN_SCHEMA;
  run_id: string;
  created_at: string;
  git_sha: string;
  phase: "retrieval" | "answer";
  golden: {
    file: string;
    version: string;
    n_total: number;
    subset: string;
    subset_ids_hash: string | null;
  };
  baseline_config_id: string;
  budget: {
    max_cost_usd: number;
    spent_usd: number;
    aborted: boolean;
    abort_reason: string | null;
  };
  configs: LabConfigResult[];
  comparisons: LabComparison[];
  warnings: string[];
};

export type ParseResult =
  { ok: true; run: ExperimentRun } | { ok: false; error: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function incomplete(detail: string): ParseResult {
  return {
    ok: false,
    error: `Plik experiment-run.v1 jest niekompletny: ${detail}.`,
  };
}

function parseCase(raw: unknown, index: number): LabCase | string {
  if (!isRecord(raw)) return `cases[${index}] nie jest obiektem`;
  if (typeof raw.case_id !== "string" || typeof raw.kind !== "string") {
    return `cases[${index}] nie ma case_id/kind`;
  }
  if (!Array.isArray(raw.degraded) || !Array.isArray(raw.returned_chunk_ids)) {
    return `cases[${index}] nie ma degraded/returned_chunk_ids`;
  }
  return raw as LabCase;
}

function parseConfig(raw: unknown, index: number): LabConfigResult | string {
  if (!isRecord(raw)) return `configs[${index}] nie jest obiektem`;
  if (typeof raw.config_id !== "string" || typeof raw.collection !== "string") {
    return `configs[${index}] nie ma config_id/collection`;
  }
  if (
    !isRecord(raw.params) ||
    !isNumber(raw.params.chunk_max_chars) ||
    !isNumber(raw.params.top_k)
  ) {
    return `configs[${index}] nie ma params.chunk_max_chars/top_k`;
  }
  if (!isRecord(raw.summary) || !isRecord(raw.summary.quality)) {
    return `configs[${index}] nie ma summary.quality`;
  }
  if (
    !isNumber(raw.summary.quality.hit_at_k) ||
    !isRecord(raw.summary.latency_ms)
  ) {
    return `configs[${index}] nie ma hit_at_k/latency_ms`;
  }
  if (
    !isNumber(raw.summary.latency_ms.p50) ||
    !isNumber(raw.summary.latency_ms.p95)
  ) {
    return `configs[${index}] nie ma latency p50/p95`;
  }
  if (
    !isNumber(raw.summary.cost_usd) ||
    !isNumber(raw.summary.context_chars_mean)
  ) {
    return `configs[${index}] nie ma cost_usd/context_chars_mean`;
  }
  if (!isRecord(raw.by_kind) || !Array.isArray(raw.cases)) {
    return `configs[${index}] nie ma by_kind/cases`;
  }
  for (const [caseIndex, item] of raw.cases.entries()) {
    const parsed = parseCase(item, caseIndex);
    if (typeof parsed === "string") return `${raw.config_id}: ${parsed}`;
  }
  return raw as LabConfigResult;
}

function parseComparison(raw: unknown, index: number): LabComparison | string {
  if (!isRecord(raw)) return `comparisons[${index}] nie jest obiektem`;
  if (
    typeof raw.config_id !== "string" ||
    typeof raw.metric !== "string" ||
    typeof raw.reliable !== "boolean" ||
    !isNumber(raw.delta)
  ) {
    return `comparisons[${index}] nie ma config_id/metric/delta/reliable`;
  }
  return raw as LabComparison;
}

export function parseExperimentRun(text: string): ParseResult {
  let raw: unknown;
  try {
    raw = JSON.parse(text) as unknown;
  } catch {
    return { ok: false, error: "Plik nie jest poprawnym JSON." };
  }
  if (!isRecord(raw)) {
    return {
      ok: false,
      error: "Plik nie zawiera obiektu wyniku eksperymentu.",
    };
  }
  const schema = raw.schema;
  if (schema !== EXPERIMENT_RUN_SCHEMA) {
    const shown = typeof schema === "string" ? schema : "brak pola schema";
    return {
      ok: false,
      error: `Nieznana wersja schematu (${shown}). UI obsługuje tylko ${EXPERIMENT_RUN_SCHEMA}.`,
    };
  }
  if (
    typeof raw.run_id !== "string" ||
    typeof raw.baseline_config_id !== "string"
  ) {
    return incomplete("brak run_id albo baseline_config_id");
  }
  if (!isRecord(raw.budget) || typeof raw.budget.aborted !== "boolean") {
    return incomplete("brak budget.aborted");
  }
  if (
    !Array.isArray(raw.warnings) ||
    !raw.warnings.every((item) => typeof item === "string")
  ) {
    return incomplete("warnings musi być listą napisów");
  }
  if (!Array.isArray(raw.configs) || !Array.isArray(raw.comparisons)) {
    return incomplete("brak configs albo comparisons");
  }
  const configs: LabConfigResult[] = [];
  for (const [index, item] of raw.configs.entries()) {
    const parsed = parseConfig(item, index);
    if (typeof parsed === "string") return incomplete(parsed);
    configs.push(parsed);
  }
  const comparisons: LabComparison[] = [];
  for (const [index, item] of raw.comparisons.entries()) {
    const parsed = parseComparison(item, index);
    if (typeof parsed === "string") return incomplete(parsed);
    comparisons.push(parsed);
  }
  return {
    ok: true,
    run: {
      ...(raw as ExperimentRun),
      configs,
      comparisons,
      warnings: raw.warnings,
    },
  };
}
