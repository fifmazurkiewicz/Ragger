import type { BenchStageId } from "./benchReportTypes";

export type SmokeStageSnapshot = {
  hit_at: Record<string, boolean>;
  recall_at: Record<string, number>;
  mrr?: number | null;
  "ndcg@10"?: number | null;
};

export type SmokeReport = {
  run_id: string;
  golden_version: string;
  case_count: number;
  evaluated_count: number;
  skipped_abstain: number;
  config: { top_k: number };
  metrics: Record<BenchStageId, Record<string, number>>;
  per_case: Array<{
    case_id: string;
    stages: Record<BenchStageId, SmokeStageSnapshot>;
  }>;
};
