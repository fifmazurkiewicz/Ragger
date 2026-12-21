import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AnswerTurnTimings } from "./AnswerTurnTimings";

describe("AnswerTurnTimings", () => {
  it("formats operator timing line with Gemini, TTFT, TTLT, total", () => {
    render(
      <AnswerTurnTimings
        timings={{
          gemini_decisions: 12.4,
          ttft_ms: 180.2,
          ttlt_ms: 900.7,
          total_ms: 1100,
        }}
        degraded={[]}
      />,
    );
    expect(screen.getByRole("status").textContent).toBe(
      "Gemini 12ms · TTFT 180ms · TTLT 901ms · total 1.10s",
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

  it("renders Polish degraded note for voice/operator codes", () => {
    render(
      <AnswerTurnTimings timings={{}} degraded={["answer_unavailable"]} />,
    );
    expect(screen.getByText(/Degradacja: LLM niedostępny/)).toBeTruthy();
  });

  it("labels decision timing as skip/timeout when gemini_decisions_skipped", () => {
    render(
      <AnswerTurnTimings
        timings={{ gemini_decisions: 1200, rrf: 4 }}
        degraded={["gemini_decisions_skipped"]}
      />,
    );
    expect(
      screen.getByText("Gemini skip/timeout 1.20s · RRF 4ms"),
    ).toBeTruthy();
    expect(screen.getByText(/Degradacja: Gemini/)).toBeTruthy();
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
