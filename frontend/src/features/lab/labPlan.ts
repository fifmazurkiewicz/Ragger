export const DEFAULT_CHUNKS = [600, 1000, 1500, 2200] as const;
export const DEFAULT_TOP_KS = [1, 3, 5, 8, 12, 20] as const;
export const BASE_CHUNK = 1500;
export const BASE_TOP_K = 5;
export const DEFAULT_MAX_COST_USD = 0.5;
export const DEFAULT_UNIT_COST_USD = 0.003;

export type LabPlanConfig = { chunk_max_chars: number; top_k: number };

export function parseIntList(text: string): number[] {
  return [
    ...new Set(
      text
        .split(",")
        .map((part) => Number(part.trim()))
        .filter((n) => Number.isInteger(n) && n > 0),
    ),
  ].sort((a, b) => a - b);
}

export function planLabConfigs(
  chunks: readonly number[] = DEFAULT_CHUNKS,
  topKs: readonly number[] = DEFAULT_TOP_KS,
  grid = false,
): LabPlanConfig[] {
  const chunkList = [...new Set(chunks)].sort((a, b) => a - b);
  const topList = [...new Set(topKs)].sort((a, b) => a - b);
  const pairs: Array<[number, number]> = grid
    ? chunkList.flatMap((chunk) =>
        topList.map((topK) => [chunk, topK] as [number, number]),
      )
    : [
        ...chunkList.map((chunk) => [chunk, BASE_TOP_K] as [number, number]),
        ...topList.map((topK) => [BASE_CHUNK, topK] as [number, number]),
      ];
  const seen = new Set<string>([`${BASE_CHUNK}:${BASE_TOP_K}`]);
  const out: LabPlanConfig[] = [
    { chunk_max_chars: BASE_CHUNK, top_k: BASE_TOP_K },
  ];
  for (const [chunk, topK] of pairs) {
    const key = `${chunk}:${topK}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ chunk_max_chars: chunk, top_k: topK });
  }
  return out;
}

export function subsetCaseCount(subset: string): number {
  if (subset === "lab-core") return 30;
  if (subset === "abstain") return 20;
  return 94;
}

export function estimateLabPlan(input: {
  nConfigs: number;
  nCases: number;
  repeats: number;
  phase: "retrieval" | "answer";
  unitCostUsd: number | null;
}): { calls: number; estimatedUsd: number | null } {
  const repeats = Math.max(1, input.repeats);
  const calls =
    input.nConfigs *
    (1 +
      input.nCases * repeats +
      (input.phase === "answer" ? input.nCases : 0));
  const estimatedUsd =
    input.unitCostUsd == null
      ? null
      : Math.round(calls * input.unitCostUsd * 10000) / 10000;
  return { calls, estimatedUsd };
}

export function formatUsd(value: number): string {
  return value.toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
}
