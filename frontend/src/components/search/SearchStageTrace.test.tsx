import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it } from "vitest";
import type { SearchTrace } from "../../api/types";
import { SearchStageTrace } from "./SearchStageTrace";

const trace: SearchTrace = {
  bm25: Array.from({ length: 3 }, (_, i) => ({
    chunk_id: `a${i}`,
    rank: i + 1,
    score: 3 - i,
  })),
  knn: [{ chunk_id: "a0", rank: 1, score: 0.9 }],
  rrf: [
    {
      chunk_id: "a0",
      rank: 1,
      score: 0.03,
      bm25: { rank: 1, score: 3 },
      knn: { rank: 1, score: 0.9 },
    },
  ],
  drex: [{ chunk_id: "a0", rank: 1, score: 0.03, p_yes: 0.97 }],
  rerank: [{ chunk_id: "a0", rank: 1, score: 0.91 }],
  rerank_skipped: false,
};

afterEach(() => {
  cleanup();
  localStorage.clear();
});

beforeEach(() => {
  localStorage.clear();
});

it("keeps each stage table collapsed by default with candidate count", () => {
  const { container } = render(<SearchStageTrace trace={trace} />);
  expect(screen.getByText(/IDX-07/)).toBeTruthy();
  const bm25Details = Array.from(container.querySelectorAll("details")).find(
    (el) => el.querySelector("summary")?.textContent?.includes("BM25"),
  );
  expect(bm25Details?.open).toBe(false);
  expect(bm25Details?.querySelector("summary")?.textContent).toMatch(/\(3\)/);
});

it("lists candidates per stage after expanding", () => {
  const { container } = render(<SearchStageTrace trace={trace} />);
  const drexDetails = Array.from(container.querySelectorAll("details")).find(
    (el) => el.querySelector("summary")?.textContent?.includes("Drex Max"),
  );
  expect(drexDetails?.open).toBe(false);
  fireEvent.click(drexDetails!.querySelector("summary")!);
  expect(drexDetails?.open).toBe(true);
  expect(within(drexDetails!).getByText("0.97")).toBeTruthy();
});
