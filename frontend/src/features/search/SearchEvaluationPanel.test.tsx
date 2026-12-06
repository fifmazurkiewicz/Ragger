import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it } from "vitest";
import { SearchEvaluationPanel } from "./SearchEvaluationPanel";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

beforeEach(() => {
  localStorage.clear();
});

it("collapses evaluation panel by default and keeps thumbs in summary", () => {
  const { container } = render(
    <SearchEvaluationPanel
      traceId="tr_1"
      query="pytanie"
      queryClass="retrieve"
      fragments={[
        {
          rank: 1,
          chunk_id: "c1",
          doc_id: "d1",
          title: "T",
          page: 1,
          text: "frag",
          score: 1,
          source: { label: "L" },
        },
      ]}
      vote={null}
      onVote={() => {}}
    />,
  );

  expect(
    screen.getByText(/Ocena wyników \/ Dodaj do golden setu/),
  ).toBeTruthy();
  expect(screen.getByRole("button", { name: "Przydatne (👍)" })).toBeTruthy();
  const details = container.querySelector("details");
  expect(details?.open).toBe(false);
});
