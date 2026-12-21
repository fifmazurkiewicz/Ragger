import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { Fragment } from "../../api/types";
import { ResultsList } from "./ResultsList";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

function longFragment(lines: number): Fragment {
  return {
    rank: 1,
    chunk_id: "c1",
    doc_id: "d1",
    title: "Czytelny tytuł",
    page: 2,
    text: Array.from({ length: lines }, (_, i) => `Linia wyniku ${i + 1}`).join(
      "\n",
    ),
    score: 0.91,
    source: { label: "techniczny-slug, s. 2" },
    stages: {
      bm25: { rank: 1, score: 12 },
      knn: { rank: 2, score: 0.8 },
      rrf: { rank: 1, score: 0.03 },
      gemini_decisions: { p_yes: 0.95 },
      rerank: { rank: 1, score: 0.91 },
    },
  };
}

it("wraps documents section and each result in details", () => {
  const { container } = render(<ResultsList fragments={[longFragment(40)]} />);
  expect(screen.getByText("Dokumenty")).toBeTruthy();
  expect(screen.getByText("Czytelny tytuł, s. 2")).toBeTruthy();
  expect(screen.queryByText(/techniczny-slug/)).toBeNull();
  const details = container.querySelectorAll("details");
  expect(details.length).toBeGreaterThanOrEqual(2);
});

it("keeps result header visible and offers Pokaż całość for long text", () => {
  const { container } = render(<ResultsList fragments={[longFragment(40)]} />);
  const docDetails = Array.from(container.querySelectorAll("details")).find(
    (el) =>
      el
        .querySelector("summary")
        ?.textContent?.includes("Czytelny tytuł, s. 2"),
  )!;
  fireEvent.click(docDetails.querySelector("summary")!);
  expect(screen.getByText(/score 0\.910/)).toBeTruthy();
  expect(screen.getByText(/BM25/)).toBeTruthy();
  const showAll = screen.getByRole("button", { name: /Pokaż całość/i });
  expect(showAll).toBeTruthy();
  fireEvent.click(showAll);
  expect(screen.getByRole("button", { name: /Zwiń/i })).toBeTruthy();
});

it("does not show Pokaż całość for short fragments", () => {
  const { container } = render(<ResultsList fragments={[longFragment(2)]} />);
  const docDetails = Array.from(container.querySelectorAll("details")).find(
    (el) =>
      el
        .querySelector("summary")
        ?.textContent?.includes("Czytelny tytuł, s. 2"),
  )!;
  fireEvent.click(docDetails.querySelector("summary")!);
  expect(screen.queryByRole("button", { name: /Pokaż całość/i })).toBeNull();
});
