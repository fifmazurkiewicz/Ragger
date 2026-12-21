import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { StageBadges } from "./StageBadges";

it("renders all five stage badges from debug stages", () => {
  render(
    <StageBadges
      resultRank={1}
      stages={{
        bm25: { rank: 1, score: 10 },
        knn: { rank: 2, score: 0.8 },
        rrf: { rank: 1, score: 0.03 },
        drex: { p_yes: 0.97 },
        rerank: { rank: 1, score: 0.91 },
      }}
    />,
  );
  expect(
    screen.getByRole("list", { name: /Etapy rankingu dla wyniku #1/ }),
  ).toBeTruthy();
  expect(screen.getByText("BM25")).toBeTruthy();
  expect(screen.getByText("kNN")).toBeTruthy();
  expect(screen.getByText("RRF")).toBeTruthy();
  expect(screen.getByText("Decyzja")).toBeTruthy();
  expect(screen.getByText("Cohere")).toBeTruthy();
  expect(screen.getByText(/#1 \(10\.0\)/)).toBeTruthy();
  expect(screen.getByText(/P\(tak\) 0\.97/)).toBeTruthy();
});

it("shows drex rejection note when p_yes is below threshold", () => {
  render(
    <StageBadges
      stages={{
        bm25: { rank: 5, score: 3 },
        drex: { p_yes: 0.4 },
      }}
    />,
  );
  expect(screen.getByText(/odpadł na etapie decyzji/i)).toBeTruthy();
});

it("reads the new gemini_decisions stage and prefers it over deprecated drex", () => {
  render(
    <StageBadges
      stages={{
        bm25: { rank: 5, score: 3 },
        drex: { p_yes: 0.9 },
        gemini_decisions: { p_yes: 0.31 },
      }}
    />,
  );
  expect(
    screen.getByText(/odpadł na etapie decyzji: P\(tak\) 0\.31/i),
  ).toBeTruthy();
});
