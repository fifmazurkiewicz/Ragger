import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AnswerTurnTimings } from "./AnswerTurnTimings";

describe("AnswerTurnTimings", () => {
  it("formats operator timing line with Drex, TTFT, TTLT, total", () => {
    render(
      <AnswerTurnTimings
        timings={{ drex: 12.4, ttft_ms: 180.2, ttlt_ms: 900.7, total_ms: 1100 }}
        degraded={[]}
      />,
    );
    expect(screen.getByRole("status").textContent).toBe(
      "Drex 12ms · TTFT 180ms · TTLT 901ms · total 1.10s",
    );
  });

  it("orders search funnel keys before generation timings", () => {
    render(
      <AnswerTurnTimings
        timings={{
          bm25_knn: 22,
          rrf: 5,
          rerank: 30,
          ttft_ms: 100,
        }}
        degraded={[]}
      />,
    );
    expect(
      screen.getByText("BM25+kNN 22ms · RRF 5ms · rerank 30ms · TTFT 100ms"),
    ).toBeTruthy();
  });

  it("renders degraded note", () => {
    render(
      <AnswerTurnTimings timings={{}} degraded={["answer_unavailable"]} />,
    );
    expect(
      screen.getByText(/degraded: answer_unavailable/).textContent,
    ).toMatch(/answer_unavailable/);
  });

  it("labels Drex timing as skip/timeout when drex_skipped", () => {
    render(
      <AnswerTurnTimings
        timings={{ drex: 1200, rrf: 4 }}
        degraded={["drex_skipped"]}
      />,
    );
    expect(
      screen.getByText("Drex skip/timeout 1.20s · RRF 4ms"),
    ).toBeTruthy();
    expect(screen.getByText(/degraded: drex_skipped/)).toBeTruthy();
  });

  it("labels rerank timing as skip when rerank_skipped", () => {
    render(
      <AnswerTurnTimings
        timings={{ rerank: 50 }}
        degraded={["rerank_skipped"]}
      />,
    );
    expect(screen.getByText("rerank skip 50ms")).toBeTruthy();
  });
});
