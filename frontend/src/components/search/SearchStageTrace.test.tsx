import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { SearchTrace } from "../../api/types";
import { SearchStageTrace } from "./SearchStageTrace";

vi.mock("../../api/client", () => ({
  getChunkContent: vi.fn(async (id: string) => ({
    chunk_id: id,
    doc_id: "d1",
    title: "Doc",
    page: 1,
    page_end: null,
    section: null,
    kind: "text" as const,
    text: `Treść ${id}`,
    path: "Doc",
  })),
}));

const trace: SearchTrace = {
  bm25: [
    { chunk_id: "a0", rank: 1, score: 3 },
    { chunk_id: "a1", rank: 2, score: 2 },
    { chunk_id: "a2", rank: 3, score: 1 },
  ],
  knn: [
    { chunk_id: "a0", rank: 1, score: 0.9 },
    { chunk_id: "b1", rank: 2, score: 0.5 },
  ],
  rrf: [
    {
      chunk_id: "a0",
      rank: 1,
      score: 0.03,
      bm25: { rank: 1, score: 3 },
      knn: { rank: 1, score: 0.9 },
    },
    {
      chunk_id: "low",
      rank: 2,
      score: 0.01,
      bm25: { rank: 4, score: 0.5 },
      knn: { rank: null, score: null },
    },
    {
      chunk_id: "high",
      rank: 3,
      score: 0.05,
      bm25: { rank: null, score: null },
      knn: { rank: 2, score: 0.5 },
    },
  ],
  gemini_decisions: [
    { chunk_id: "a0", rank: 1, score: 0.03, p_yes: 0.97 },
    { chunk_id: "z", rank: 2, score: 0.1, p_yes: 0.4 },
  ],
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

it("keeps BM25‖kNN table collapsed by default", () => {
  const { container } = render(<SearchStageTrace trace={trace} />);
  expect(screen.getByText("Kandydaci na kolejnych etapach")).toBeTruthy();
  expect(screen.queryByText(/IDX-07|debug=true|D-122/)).toBeNull();
  const details = Array.from(container.querySelectorAll("details")).find((el) =>
    el.querySelector("summary")?.textContent?.includes("BM25 ‖ kNN"),
  );
  expect(details?.open).toBe(false);
});

it("shows side-by-side shared markers after expanding BM25‖kNN", () => {
  const { container } = render(<SearchStageTrace trace={trace} />);
  const details = Array.from(container.querySelectorAll("details")).find((el) =>
    el.querySelector("summary")?.textContent?.includes("BM25 ‖ kNN"),
  )!;
  fireEvent.click(details.querySelector("summary")!);
  expect(within(details).getAllByText(/wspólny/).length).toBeGreaterThan(0);
  expect(
    within(details).getByRole("columnheader", { name: "BM25" }),
  ).toBeTruthy();
  expect(
    within(details).getByRole("columnheader", { name: "kNN" }),
  ).toBeTruthy();
});

it("sorts RRF by score descending when expanded", () => {
  const { container } = render(<SearchStageTrace trace={trace} />);
  const details = Array.from(container.querySelectorAll("details")).find((el) =>
    el.querySelector("summary")?.textContent?.includes("RRF"),
  )!;
  fireEvent.click(details.querySelector("summary")!);
  const buttons = within(details).getAllByRole("button");
  const ids = buttons.map((b) => b.textContent ?? "");
  const highIdx = ids.findIndex((t) => t.includes("high"));
  const lowIdx = ids.findIndex((t) => t.includes("low"));
  expect(highIdx).toBeGreaterThanOrEqual(0);
  expect(lowIdx).toBeGreaterThan(highIdx);
});

it("shows #BM25 #kNN and #RRF on RRF rows", () => {
  const { container } = render(<SearchStageTrace trace={trace} />);
  const details = Array.from(container.querySelectorAll("details")).find((el) =>
    el.querySelector("summary")?.textContent?.includes("RRF"),
  )!;
  fireEvent.click(details.querySelector("summary")!);
  expect(
    within(details).getByRole("columnheader", { name: "#BM25" }),
  ).toBeTruthy();
  expect(
    within(details).getByRole("columnheader", { name: "#kNN" }),
  ).toBeTruthy();
  expect(
    within(details).getByRole("columnheader", { name: "#RRF" }),
  ).toBeTruthy();
  const rows = within(details).getAllByRole("row").slice(1);
  // score-sorted: high, a0, low — cells: #, chunk, #BM25, #kNN, #RRF
  const highCells = within(rows[0]!).getAllByRole("cell");
  expect(highCells[2]?.textContent).toBe("—");
  expect(highCells[3]?.textContent).toMatch(/^2/);
  expect(highCells[4]?.textContent).toBe("3");
  const lowCells = within(rows[2]!).getAllByRole("cell");
  expect(lowCells[2]?.textContent).toMatch(/^4/);
  expect(lowCells[3]?.textContent).toBe("—");
  expect(lowCells[4]?.textContent).toBe("2");
});

it("shows #BM25 #kNN and #RRF on decision and Cohere rows", () => {
  const { container } = render(<SearchStageTrace trace={trace} />);
  const decisionDetails = Array.from(
    container.querySelectorAll("details"),
  ).find((el) =>
    el.querySelector("summary")?.textContent?.includes("Gemini decisions"),
  )!;
  fireEvent.click(decisionDetails.querySelector("summary")!);
  expect(
    within(decisionDetails).getByRole("columnheader", { name: "#BM25" }),
  ).toBeTruthy();
  expect(
    within(decisionDetails).getByRole("columnheader", { name: "#kNN" }),
  ).toBeTruthy();
  expect(
    within(decisionDetails).getByRole("columnheader", { name: "#RRF" }),
  ).toBeTruthy();
  const decisionRows = within(decisionDetails).getAllByRole("row").slice(1);
  // score-sorted: z (0.1), a0 (0.03) — cells: #, chunk, #BM25, #kNN, #RRF, P(tak)
  expect(within(decisionRows[0]!).getAllByRole("cell")[2]?.textContent).toBe(
    "—",
  );
  expect(within(decisionRows[0]!).getAllByRole("cell")[3]?.textContent).toBe(
    "—",
  );
  expect(within(decisionRows[0]!).getAllByRole("cell")[4]?.textContent).toBe(
    "—",
  );
  expect(within(decisionRows[1]!).getAllByRole("cell")[2]?.textContent).toBe(
    "1",
  );
  expect(within(decisionRows[1]!).getAllByRole("cell")[3]?.textContent).toBe(
    "1",
  );
  expect(within(decisionRows[1]!).getAllByRole("cell")[4]?.textContent).toBe(
    "1",
  );

  const cohereDetails = Array.from(container.querySelectorAll("details")).find(
    (el) => el.querySelector("summary")?.textContent?.includes("Cohere"),
  )!;
  fireEvent.click(cohereDetails.querySelector("summary")!);
  expect(
    within(cohereDetails).getByRole("columnheader", { name: "#BM25" }),
  ).toBeTruthy();
  expect(
    within(cohereDetails).getByRole("columnheader", { name: "#kNN" }),
  ).toBeTruthy();
  expect(
    within(cohereDetails).getByRole("columnheader", { name: "#RRF" }),
  ).toBeTruthy();
  const cohereRows = within(cohereDetails).getAllByRole("row").slice(1);
  // a0: BM25=1, kNN=1, RRF=1
  expect(within(cohereRows[0]!).getAllByRole("cell")[2]?.textContent).toBe("1");
  expect(within(cohereRows[0]!).getAllByRole("cell")[3]?.textContent).toBe("1");
  expect(within(cohereRows[0]!).getAllByRole("cell")[4]?.textContent).toBe("1");
});

it("lists rejected decision chunks with #BM25 #kNN #RRF", () => {
  const { container } = render(
    <SearchStageTrace
      trace={trace}
      decisionRejected={[
        {
          chunk_id: "a0",
          source: { label: "Doc, s. 1" },
          page: 1,
          p_yes: 0.2,
        },
        {
          chunk_id: "rej1",
          source: { label: "Doc, s. 2" },
          page: 2,
          p_yes: 0.12,
        },
      ]}
    />,
  );
  const details = Array.from(container.querySelectorAll("details")).find((el) =>
    el.querySelector("summary")?.textContent?.includes("Gemini decisions"),
  )!;
  fireEvent.click(details.querySelector("summary")!);
  expect(within(details).getByText(/Odrzuceni na etapie decyzji/)).toBeTruthy();
  const rejectedTable = within(details)
    .getByText(/Odrzuceni na etapie decyzji/)
    .closest("div")!;
  expect(
    within(rejectedTable).getAllByRole("columnheader", { name: "#BM25" })
      .length,
  ).toBeGreaterThan(0);
  const rejRows = within(rejectedTable).getAllByRole("row").slice(1);
  // a0 first (higher p_yes): BM25=1, kNN=1, RRF=1, P=0.20
  expect(within(rejRows[0]!).getAllByRole("cell")[1]?.textContent).toBe("1");
  expect(within(rejRows[0]!).getAllByRole("cell")[2]?.textContent).toBe("1");
  expect(within(rejRows[0]!).getAllByRole("cell")[3]?.textContent).toBe("1");
  // rej1 outside RRF → —
  expect(within(rejRows[1]!).getAllByRole("cell")[1]?.textContent).toBe("—");
  expect(within(rejRows[1]!).getAllByRole("cell")[2]?.textContent).toBe("—");
  expect(within(rejRows[1]!).getAllByRole("cell")[3]?.textContent).toBe("—");
  expect(within(details).getByText("0.12")).toBeTruthy();
});

it("loads chunk content lazily on disclosure", async () => {
  const { getChunkContent } = await import("../../api/client");
  const { container } = render(<SearchStageTrace trace={trace} />);
  const details = Array.from(container.querySelectorAll("details")).find((el) =>
    el.querySelector("summary")?.textContent?.includes("RRF"),
  )!;
  fireEvent.click(details.querySelector("summary")!);
  const first = within(details).getAllByRole("button")[0]!;
  fireEvent.click(first);
  expect(getChunkContent).toHaveBeenCalled();
  expect(await screen.findByText(/Treść/)).toBeTruthy();
});
