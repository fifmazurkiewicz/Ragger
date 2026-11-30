import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import type { SearchTrace } from "../../api/types";
import { SearchStageTrace } from "./SearchStageTrace";

const trace: SearchTrace = {
  bm25: [{ chunk_id: "a", rank: 1, score: 3 }],
  knn: [{ chunk_id: "a", rank: 1, score: 0.9 }],
  rrf: [
    {
      chunk_id: "a",
      rank: 1,
      score: 0.03,
      bm25: { rank: 1, score: 3 },
      knn: { rank: 1, score: 0.9 },
    },
  ],
  drex: [{ chunk_id: "a", rank: 1, score: 0.03, p_yes: 0.97 }],
  rerank: [{ chunk_id: "a", rank: 1, score: 0.91 }],
  rerank_skipped: false,
};

it("lists candidates per stage from debug trace", () => {
  render(<SearchStageTrace trace={trace} />);
  expect(screen.getByText(/IDX-07/)).toBeTruthy();
  expect(screen.getAllByText("a").length).toBeGreaterThan(0);
  expect(screen.getByText("0.97")).toBeTruthy();
});
