export type BenchStageId = "bm25" | "knn" | "rrf";

export type BenchReport = {
  run_id: string;
  generated_at: string;
  golden_version: string;
  case_count: number;
  evaluated_count: number;
  metrics: Record<BenchStageId, Record<string, number>>;
};

export const HIT_COLUMNS = [1, 5, 10] as const;
