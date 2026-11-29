import { expect, it } from "vitest";
import { formatStageChips } from "./stageChips";

it("formats R1 stage chips with drex and cohere", () => {
  const chips = formatStageChips({
    bm25: { rank: 3, score: 12 },
    knn: { rank: 1, score: 0.88 },
    rrf: { rank: 1, score: 0.03 },
    drex: { p_yes: 0.97 },
    rerank: { rank: 1, score: 0.91 },
  });
  expect(chips).toContain("BM25 #3 (12.0)");
  expect(chips).toContain("P(tak) 0.97");
  expect(chips).toContain("Cohere #1 (0.910)");
});
