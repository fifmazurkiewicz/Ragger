import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { Fragment } from "../../api/types";
import { ResultsList } from "./ResultsList";

afterEach(() => cleanup());

function longFragment(lines: number): Fragment {
  return {
    rank: 1,
    chunk_id: "c1",
    doc_id: "d1",
    title: "Doc",
    page: 2,
    text: Array.from({ length: lines }, (_, i) => `Linia wyniku ${i + 1}`).join(
      "\n",
    ),
    score: 0.91,
    source: { label: "Doc, s. 2" },
    stages: {
      bm25: { rank: 1, score: 12 },
      knn: { rank: 2, score: 0.8 },
      rrf: { rank: 1, score: 0.03 },
      drex: { p_yes: 0.95 },
      rerank: { rank: 1, score: 0.91 },
    },
  };
}

it("keeps result header visible and offers Pokaż całość for long text", () => {
  render(<ResultsList fragments={[longFragment(40)]} />);
  expect(screen.getByText("Wyniki")).toBeTruthy();
  expect(screen.getByText("Doc, s. 2")).toBeTruthy();
  expect(screen.getByText(/score 0\.910/)).toBeTruthy();
  expect(screen.getByText(/BM25/)).toBeTruthy();
  const showAll = screen.getByRole("button", { name: /Pokaż całość/i });
  expect(showAll).toBeTruthy();
  fireEvent.click(showAll);
  expect(screen.getByRole("button", { name: /Zwiń/i })).toBeTruthy();
});

it("does not show Pokaż całość for short fragments", () => {
  render(<ResultsList fragments={[longFragment(2)]} />);
  expect(screen.queryByRole("button", { name: /Pokaż całość/i })).toBeNull();
});
