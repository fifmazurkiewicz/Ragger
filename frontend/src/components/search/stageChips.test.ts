import { expect, it } from "vitest";
import { buildStageBadges, formatStageChips } from "./stageChips";

it("formats R1 stage chips with decision and cohere", () => {
  const chips = formatStageChips({
    bm25: { rank: 3, score: 12 },
    knn: { rank: 1, score: 0.88 },
    rrf: { rank: 1, score: 0.03 },
    gemini_decisions: { p_yes: 0.97 },
    rerank: { rank: 1, score: 0.91 },
  });
  expect(chips).toContain("BM25 #3 (12.0)");
  expect(chips).toContain("P(tak) 0.97");
  expect(chips).toContain("Cohere #1 (0.910)");
});

it("buildStageBadges covers bm25/knn/rrf/decision/cohere keys", () => {
  const keys = buildStageBadges({
    bm25: { rank: 1, score: 1 },
    knn: { rank: 1, score: 1 },
    rrf: { rank: 1, score: 1 },
    gemini_decisions: { p_yes: 0.5 },
    rerank: { rank: 2, score: 0.5 },
  }).map((b) => b.key);
  expect(keys).toEqual(["bm25", "knn", "rrf", "decision", "cohere"]);
});
