import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it } from "vitest";
import type { StageEvent } from "../../api/types";
import { SearchFunnel } from "./SearchFunnel";
import { buildFunnelRows, funnelRowsSumMs } from "./funnelUtils";

const degradedLabels = {
  gemini_decisions_skipped: "Decyzje pominięte",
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
        { stage: "gemini_decisions", elapsed_ms: 388, candidates: 11 },
        { stage: "rerank", elapsed_ms: 210, candidates: 5 },
      ]}
      timingsMs={{
        bm25_knn: 41,
        rrf: 3,
        gemini_decisions: 388,
        rerank: 210,
        total: 6300,
      }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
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
        { stage: "gemini_decisions", elapsed_ms: 388, candidates: 11 },
        { stage: "rerank", elapsed_ms: 210, candidates: 5 },
      ]}
      timingsMs={{
        bm25_knn: 41,
        rrf: 3,
        gemini_decisions: 388,
        rerank: 210,
        total: 642,
      }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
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
  expect(
    screen.getByRole("rowheader", { name: /Gemini decisions/i }),
  ).toBeTruthy();
  expect(screen.getByRole("rowheader", { name: /Cohere/i })).toBeTruthy();
  expect(
    screen.getByRole("row", { name: /Gemini decisions.*30 → 11/i }),
  ).toBeTruthy();
});

it("shows separate BM25 and kNN candidate counts from stage event", () => {
  const { container } = render(
    <SearchFunnel
      stageEvents={[
        {
          stage: "bm25_knn",
          elapsed_ms: 40,
          candidates: 45,
          bm25_candidates: 28,
          knn_candidates: 30,
        },
        { stage: "rrf", elapsed_ms: 2, candidates: 30 },
      ]}
      timingsMs={{ bm25_knn: 40, rrf: 2, total: 50 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
      diagnosticMode={false}
    />,
  );
  fireEvent.click(container.querySelector("summary")!);
  expect(screen.getByRole("row", { name: /BM25.*28/i })).toBeTruthy();
  expect(screen.getByRole("row", { name: /kNN.*30/i })).toBeTruthy();
  expect(screen.getByRole("row", { name: /RRF.*45 → 30/i })).toBeTruthy();
});

it("marks skipped stages with text, not color alone", () => {
  const { container } = render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 41, candidates: 30 },
        { stage: "rrf", elapsed_ms: 3, candidates: 30 },
        {
          stage: "gemini_decisions",
          elapsed_ms: 0,
          candidates: 30,
          status: "error",
          reason: "błąd dostawcy",
        },
      ]}
      timingsMs={{ bm25_knn: 41, rrf: 3, total: 44 }}
      degraded={["gemini_decisions_skipped", "rerank_skipped"]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
      diagnosticMode
      decision={{
        decider: "gemini_decisions",
      }}
    />,
  );

  fireEvent.click(container.querySelector("summary")!);
  expect(screen.getAllByText(/błąd dostawcy/i).length).toBeGreaterThan(0);
  expect(
    screen.getAllByText(/pominięto: rerank_skipped/i).length,
  ).toBeGreaterThan(0);
});

it("always shows decision row for Gemini with model name", () => {
  const { container } = render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 10, candidates: 20 },
        { stage: "rrf", elapsed_ms: 2, candidates: 20 },
        {
          stage: "gemini_decisions",
          elapsed_ms: 100,
          candidates: 8,
          status: "ok",
          model: "google/gemini-decision-1",
        },
      ]}
      timingsMs={{ total: 200, gemini_decisions: 100 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
      diagnosticMode={false}
      decision={{
        decider: "gemini_decisions",
      }}
    />,
  );
  fireEvent.click(container.querySelector("summary")!);
  expect(
    screen.getByRole("rowheader", {
      name: /Gemini · google\/gemini-decision-1/i,
    }),
  ).toBeTruthy();
});

it("shows disabled decision reason when decider is none", () => {
  const { container } = render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 10, candidates: 20 },
        { stage: "rrf", elapsed_ms: 2, candidates: 20 },
        {
          stage: "gemini_decisions",
          elapsed_ms: 0,
          candidates: 20,
          status: "disabled",
          reason: "wyłączony w ustawieniach",
        },
      ]}
      timingsMs={{ total: 20 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
      diagnosticMode={false}
      decision={{ decider: "none" }}
    />,
  );
  fireEvent.click(container.querySelector("summary")!);
  expect(
    screen.getAllByText(/wyłączony w ustawieniach/i).length,
  ).toBeGreaterThan(0);
});

it("lists decision rejections in diagnostic mode", () => {
  const { container } = render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 1, candidates: 30 },
        { stage: "rrf", elapsed_ms: 1, candidates: 30 },
        { stage: "gemini_decisions", elapsed_ms: 1, candidates: 11 },
      ]}
      timingsMs={{ total: 100, gemini_decisions: 388 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[
        {
          chunk_id: "chk_x",
          source: { label: "TOiP, s. 9" },
          page: 9,
          p_yes: 0.41,
        },
      ]}
      diagnosticMode
      decision={{
        decider: "gemini_decisions",
      }}
    />,
  );

  fireEvent.click(container.querySelector("summary")!);
  fireEvent.click(screen.getByText(/Odrzuceni na etapie decyzji/));
  expect(screen.getByText(/TOiP, s. 9/)).toBeTruthy();
  expect(screen.getByText(/P\(tak\) 0\.41/)).toBeTruthy();
});

it("names the reason in the fallback banner when Gemini decisions is skipped", () => {
  render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 41, candidates: 30 },
        { stage: "rrf", elapsed_ms: 3, candidates: 30 },
        {
          stage: "gemini_decisions",
          elapsed_ms: 5000,
          candidates: 30,
          status: "timeout",
          reason: "przekroczony budżet 5 s",
        },
        { stage: "rerank", elapsed_ms: 210, candidates: 5 },
      ]}
      timingsMs={{ total: 5300 }}
      degraded={["gemini_decisions_skipped"]}
      degradedLabels={{
        gemini_decisions_skipped: "Gemini decisions pominięty",
      }}
      decisionRejected={[]}
      diagnosticMode={false}
    />,
  );
  expect(
    screen.getByText("Gemini decisions pominięty: przekroczony budżet 5 s"),
  ).toBeTruthy();
});

it("shows no reason note when nothing was skipped", () => {
  render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 41, candidates: 30 },
        {
          stage: "gemini_decisions",
          elapsed_ms: 388,
          candidates: 11,
          status: "ok",
        },
      ]}
      timingsMs={{ total: 500 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
      diagnosticMode={false}
    />,
  );
  expect(screen.queryByText(/pominięty:/)).toBeNull();
});

it("flags the soft 5 s budget and the 429 retry on a decision row that succeeded", () => {
  render(
    <SearchFunnel
      stageEvents={[
        { stage: "bm25_knn", elapsed_ms: 41, candidates: 30 },
        { stage: "rrf", elapsed_ms: 3, candidates: 30 },
        {
          stage: "gemini_decisions",
          elapsed_ms: 12000,
          candidates: 9,
          status: "ok",
          soft_budget_exceeded: true,
          retry_after_s: 5,
        },
        { stage: "rerank", elapsed_ms: 210, candidates: 5 },
      ]}
      timingsMs={{ gemini_decisions: 12000, total: 12500 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
      diagnosticMode={false}
      decision={{
        decider: "gemini_decisions",
      }}
    />,
  );
  fireEvent.click(screen.getByText(/Jak to znaleziono/));
  expect(
    screen.getByText(
      "przekroczono miękki budżet 5 s; limit dostawcy, ponowiono po 5 s",
    ),
  ).toBeTruthy();
  expect(screen.queryByText(/Tryb awaryjny rankingu/)).toBeNull();
});

it("shows the threshold used by the decision stage in debug (D-141)", () => {
  render(
    <SearchFunnel
      stageEvents={[
        { stage: "rrf", elapsed_ms: 3, candidates: 30 },
        {
          stage: "gemini_decisions",
          elapsed_ms: 388,
          candidates: 4,
          status: "ok",
          threshold: 0.9,
        },
      ]}
      timingsMs={{ rrf: 3, gemini_decisions: 388, total: 500 }}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[
        {
          chunk_id: "c1",
          source: { label: "Regulamin, s. 2" },
          page: 2,
          p_yes: 0.8,
        },
      ]}
      diagnosticMode
    />,
  );
  fireEvent.click(screen.getByText(/Jak to znaleziono/));
  expect(screen.getAllByText(/próg P\(tak\) ≥ 0\.9/).length).toBeGreaterThan(0);
  fireEvent.click(screen.getByText(/Odrzuceni na etapie decyzji/));
  expect(screen.getByText(/P\(tak\) 0\.80 < 0\.9/)).toBeTruthy();
});

it("lists rewrite, embedding and overhead so rows add up to Razem", () => {
  const timingsMs = {
    rewrite: 1400,
    bm25_knn: 700,
    bm25: 20,
    embedding: 680,
    knn: 15,
    rrf: 7,
    gemini_decisions: 302,
    rerank: 0,
    other: 555,
    total: 2964,
  };
  const stageEvents: StageEvent[] = [
    { stage: "bm25_knn", elapsed_ms: 356, candidates: 30 },
    { stage: "rrf", elapsed_ms: 7, candidates: 30 },
    { stage: "gemini_decisions", elapsed_ms: 302, candidates: 0, status: "ok" },
    { stage: "rerank", elapsed_ms: 0, candidates: 0 },
  ];
  const rows = buildFunnelRows(stageEvents, timingsMs, []);
  expect(rows.map((r) => r.key)).toEqual([
    "rewrite",
    "bm25",
    "embedding",
    "knn",
    "rrf",
    "gemini_decisions",
    "rerank",
    "other",
  ]);
  expect(funnelRowsSumMs(rows, timingsMs)).toBeCloseTo(timingsMs.total, 0);

  render(
    <SearchFunnel
      stageEvents={stageEvents}
      timingsMs={timingsMs}
      degraded={[]}
      degradedLabels={degradedLabels}
      decisionRejected={[]}
      diagnosticMode={false}
    />,
  );
  fireEvent.click(screen.getByText(/Jak to znaleziono/));
  expect(screen.getByText("Rewrite / klasyfikacja zapytania")).toBeTruthy();
  expect(screen.getByText("Embedding zapytania")).toBeTruthy();
  expect(screen.getByText("Inne / narzut")).toBeTruthy();
});
