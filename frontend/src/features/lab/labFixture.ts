/** Compact experiment-run.v1 for UI tests. Values are fixtures, not measurements. */

export const LAB_FIXTURE = {
  schema: "experiment-run.v1",
  run_id: "20261219T120000Z-ui",
  created_at: "2026-12-19T12:00:00Z",
  git_sha: "abc1234",
  phase: "retrieval",
  golden: {
    file: "golden/golden-v1.yaml",
    version: "golden-v1",
    n_total: 94,
    subset: "all",
    subset_ids_hash: null,
  },
  baseline_config_id: "c1500-k5",
  budget: {
    max_cost_usd: 0.5,
    spent_usd: 0.12,
    aborted: false,
    abort_reason: null,
  },
  configs: [
    config("c1500-k5", 1500, 5, 0.7, 400, 0.1, 2, "chunk-base"),
    config("c600-k5", 600, 5, 0.82, 520, 0.14, 1, "chunk-small"),
    config("c1500-k1", 1500, 1, 0.5, 210, 0.05, null, "chunk-k1"),
  ],
  comparisons: [
    {
      config_id: "c600-k5",
      vs: "c1500-k5",
      metric: "hit_at_k",
      delta: 0.12,
      ci95: [-0.02, 0.26],
      n_pairs: 70,
      reliable: false,
    },
    {
      config_id: "c1500-k1",
      vs: "c1500-k5",
      metric: "hit_at_k",
      delta: -0.2,
      ci95: [-0.31, -0.09],
      n_pairs: 70,
      reliable: true,
    },
  ],
  warnings: ["n<30 for some kinds; treat <8pp as noise"],
} as const;

function config(
  configId: string,
  chunk: number,
  topK: number,
  hit: number,
  p95: number,
  cost: number,
  rank: number | null,
  chunkId: string,
) {
  return {
    config_id: configId,
    params: { chunk_max_chars: chunk, top_k: topK, pipeline: null },
    collection: `ragger_exp_${chunk}`,
    ingest: {
      chunks_total: 10,
      chars_p50: chunk,
      chars_p95: chunk,
      seconds: 1,
    },
    summary: {
      n_cases: 94,
      n_scored: 70,
      n_abstain: 20,
      n_errors: 0,
      n_degraded: 0,
      quality: {
        hit_at_k: hit,
        recall_at_k: hit,
        mrr: hit,
        ndcg_at_10: hit,
        abstain_correct: 1,
      },
      context_chars_mean: chunk * topK,
      latency_ms: {
        p50: Math.round(p95 * 0.7),
        p95,
        by_stage: { bm25_knn: { p50: 10, p95: 20 } },
      },
      cost_usd: cost,
    },
    by_kind: {
      table_lookup: {
        n: 24,
        hit_at_k: hit,
        latency_p50_ms: Math.round(p95 * 0.7),
      },
      prose: {
        n: 18,
        hit_at_k: hit - 0.05,
        latency_p50_ms: Math.round(p95 * 0.7),
      },
    },
    cases: [
      {
        case_id: "table_lookup-example-001",
        kind: "table_lookup",
        hit: rank != null,
        first_evidence_rank: rank,
        recall: rank != null ? 1 : 0,
        context_chars: chunk,
        latency_ms: p95,
        degraded: configId === "c1500-k1" ? ["timeout"] : [],
        error_code: configId === "c1500-k1" ? "upstream_timeout" : null,
        returned_chunk_ids: [chunkId],
      },
    ],
  };
}
