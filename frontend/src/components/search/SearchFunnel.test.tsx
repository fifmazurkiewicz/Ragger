import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it } from "vitest";
import { SearchFunnel } from "./SearchFunnel";

const degradedLabels = {
  drex_skipped: "DREx pominięty",
  rerank_skipped: "Rerank pominięty",
};

afterEach(() => {
  cleanup();
  localStorage.clear();
});

beforeEach(() => {
  localStorage.clear();
});

it("keeps funnel collapsed by default with summary in header", () => {
  render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 41, candidates: 30 },
        { stage: "rrf", elapsed_ms: 3, candidates: 30 },
        { stage: "drex", elapsed_ms: 388, candidates: 11 },
        { stage: "rerank", elapsed_ms: 210, candidates: 5 },
      ]}
      timingsMs={{ bm25_knn: 41, rrf: 3, drex: 388, rerank: 210, total: 6300 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      drexRejected={[]}
      diagnosticMode={false}
    />,
  );

  expect(
    screen.getByText(
      /Jak to znaleziono · 30→11→5 · 6,3 s · przekroczono budżet/,
    ),
  ).toBeTruthy();
  const details = screen.getByText(/Jak to znaleziono/).closest("details");
  expect(details).toBeTruthy();
  expect(details!.open).toBe(false);
});

it("shows funnel table with stage names when expanded", () => {
  const { container } = render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 41, candidates: 30 },
        { stage: "rrf", elapsed_ms: 3, candidates: 30 },
        { stage: "drex", elapsed_ms: 388, candidates: 11 },
        { stage: "rerank", elapsed_ms: 210, candidates: 5 },
      ]}
      timingsMs={{ bm25_knn: 41, rrf: 3, drex: 388, rerank: 210, total: 642 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      drexRejected={[]}
      diagnosticMode={false}
    />,
  );

  const details = container.querySelector("details");
  expect(details).toBeTruthy();
  fireEvent.click(details!.querySelector("summary")!);
  expect(details!.open).toBe(true);
  expect(screen.getByRole("columnheader", { name: /Etap/i })).toBeTruthy();
  expect(screen.getByRole("rowheader", { name: /BM25/i })).toBeTruthy();
  expect(screen.getByRole("rowheader", { name: /kNN/i })).toBeTruthy();
  expect(screen.getByRole("rowheader", { name: /RRF/i })).toBeTruthy();
  expect(screen.getByRole("rowheader", { name: /Drex Max/i })).toBeTruthy();
  expect(screen.getByRole("rowheader", { name: /Cohere/i })).toBeTruthy();
  expect(screen.getByRole("row", { name: /Drex Max.*30 → 11/i })).toBeTruthy();
});

it("marks skipped stages with text, not color alone", () => {
  const { container } = render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 41, candidates: 30 },
        { stage: "rrf", elapsed_ms: 3, candidates: 30 },
      ]}
      timingsMs={{ bm25_knn: 41, rrf: 3, total: 44 }}
      degraded={["drex_skipped", "rerank_skipped"]}
      degradedLabels={degradedLabels}
      drexRejected={[]}
      diagnosticMode
    />,
  );

  fireEvent.click(container.querySelector("summary")!);
  expect(
    screen.getAllByText(/pominięto: drex_skipped/i).length,
  ).toBeGreaterThan(0);
  expect(
    screen.getAllByText(/pominięto: rerank_skipped/i).length,
  ).toBeGreaterThan(0);
});

it("lists drex rejections in diagnostic mode", () => {
  const { container } = render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 1, candidates: 30 },
        { stage: "rrf", elapsed_ms: 1, candidates: 30 },
        { stage: "drex", elapsed_ms: 1, candidates: 11 },
      ]}
      timingsMs={{ total: 100, drex: 388 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      drexRejected={[
        {
          chunk_id: "chk_x",
          source: { label: "TOiP, s. 9" },
          page: 9,
          p_yes: 0.41,
        },
      ]}
      diagnosticMode
    />,
  );

  fireEvent.click(container.querySelector("summary")!);
  fireEvent.click(screen.getByText(/Odrzuceni na Drex Max/));
  expect(screen.getByText(/TOiP, s. 9/)).toBeTruthy();
  expect(screen.getByText(/P\(tak\) 0\.41/)).toBeTruthy();
});
