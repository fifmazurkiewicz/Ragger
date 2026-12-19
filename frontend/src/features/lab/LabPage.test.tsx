import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { LabPage } from "./LabPage";
import { LAB_FIXTURE } from "./labFixture";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function loadRun(payload: unknown) {
  const input = screen.getByLabelText(/plik wyników eksperymentu/i);
  const file = new File([JSON.stringify(payload)], "run.json", {
    type: "application/json",
  });
  fireEvent.change(input, { target: { files: [file] } });
}

it("shows an empty state before a file is loaded", () => {
  render(<LabPage />);
  expect(screen.getByRole("heading", { name: /Laboratorium/i })).toBeTruthy();
  expect(screen.getByText(/wczytaj plik experiment-run\.v1/i)).toBeTruthy();
});

it("rejects invalid JSON and a truncated v1 without rendering results", async () => {
  render(<LabPage />);
  const input = screen.getByLabelText(/plik wyników eksperymentu/i);
  fireEvent.change(input, {
    target: {
      files: [new File(["{nope"], "bad.json", { type: "application/json" })],
    },
  });
  expect((await screen.findByRole("alert")).textContent).toMatch(/JSON/i);
  await loadRun({ ...LAB_FIXTURE, configs: [{ config_id: "x" }] });
  expect((await screen.findByRole("alert")).textContent).toMatch(
    /niekompletn/i,
  );
  expect(screen.queryByRole("table", { name: /konfiguracje/i })).toBeNull();
});

it("rejects an unknown schema and does not render results", async () => {
  render(<LabPage />);
  await loadRun({ ...LAB_FIXTURE, schema: "experiment-run.v2" });
  expect((await screen.findByRole("alert")).textContent).toMatch(/nieznan/i);
  expect(screen.queryByRole("table", { name: /konfiguracje/i })).toBeNull();
});

it("renders sortable results, heatmap, by_kind and Pareto after loading v1", async () => {
  render(<LabPage />);
  await loadRun(LAB_FIXTURE);
  const table = await screen.findByRole("table", { name: /konfiguracje/i });
  expect(within(table).getByText("c1500-k5")).toBeTruthy();
  expect(within(table).getByText("c600-k5")).toBeTruthy();
  fireEvent.click(within(table).getByRole("button", { name: /jakość/i }));
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows[0]?.textContent).toContain("c600-k5");
  expect(
    screen.getByRole("img", { name: /jakość względem p95/i }),
  ).toBeTruthy();
  expect(screen.getByRole("table", { name: /pareto/i })).toBeTruthy();
  expect(screen.getByRole("table", { name: /mapa ciepła/i })).toBeTruthy();
  expect(screen.getByRole("table", { name: /według rodzaju/i })).toBeTruthy();
});

it("does not treat reliable=false as a win", async () => {
  render(<LabPage />);
  await loadRun(LAB_FIXTURE);
  const comparisons = await screen.findByRole("table", { name: /porównania/i });
  const unreliable = within(comparisons).getByText("c600-k5").closest("tr");
  expect(unreliable).toBeTruthy();
  expect(unreliable?.textContent).toMatch(/niewiarygodn/i);
  expect(unreliable?.textContent).not.toMatch(/lepsze|gorsze|zwycię/i);
  const reliable = within(comparisons).getByText("c1500-k1").closest("tr");
  expect(reliable?.textContent).toMatch(/gorsze/i);
});

it("requires cost confirmation and never starts a paid run from the UI", async () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  render(<LabPage />);
  fireEvent.change(screen.getByLabelText(/koszt jednostkowy/i), {
    target: { value: "0.002" },
  });
  expect(screen.getAllByText(/1[,.]71/).length).toBeGreaterThan(0);
  expect(screen.getByRole("status").textContent).toMatch(/przekroczony limit/i);
  expect(
    (
      screen.getByRole("button", {
        name: /potwierdzam koszt/i,
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  fireEvent.change(screen.getByLabelText(/koszt jednostkowy/i), {
    target: { value: "0.0001" },
  });
  const confirm = screen.getByRole("button", {
    name: /potwierdzam koszt 0[,.]0855/i,
  }) as HTMLButtonElement;
  expect(confirm.disabled).toBe(false);
  expect(screen.queryByText(/--approve-cost-usd/)).toBeNull();
  fireEvent.click(confirm);
  expect(await screen.findByText(/--approve-cost-usd 0\.0855/)).toBeTruthy();
  expect(fetchMock).not.toHaveBeenCalled();
});

it("blocks cost confirmation when chunk or top_k lists are empty", () => {
  render(<LabPage />);
  fireEvent.change(screen.getByLabelText(/koszt jednostkowy/i), {
    target: { value: "0.0001" },
  });
  fireEvent.change(screen.getByLabelText(/rozmiary fragmentów/i), {
    target: { value: "" },
  });
  expect(screen.getByRole("status").textContent).toMatch(/top_k/i);
  expect(
    (
      screen.getByRole("button", {
        name: /potwierdzam koszt/i,
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
});

it("blocks cost confirmation when the run limit is not a positive number", () => {
  render(<LabPage />);
  fireEvent.change(screen.getByLabelText(/koszt jednostkowy/i), {
    target: { value: "0.0001" },
  });
  fireEvent.change(screen.getByLabelText(/limit przebiegu/i), {
    target: { value: "abc" },
  });
  expect(screen.getByRole("status").textContent).toMatch(/niepoprawny limit/i);
  expect(
    (
      screen.getByRole("button", {
        name: /potwierdzam koszt/i,
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  expect(screen.queryByText(/--approve-cost-usd/)).toBeNull();
});

it("loads chunk text through GET /v1/chunks/{id} in case drill-down", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/v1/chunks/chunk-small") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              chunk_id: "chunk-small",
              doc_id: "doc-1",
              title: "Regulamin",
              page: 2,
              kind: "text",
              text: "Treść fragmentu laboratoryjnego",
              path: "docs/a.pdf",
            }),
          ),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  render(<LabPage />);
  await loadRun(LAB_FIXTURE);
  fireEvent.click(
    await screen.findByRole("button", { name: /table_lookup-example-001/i }),
  );
  expect(screen.getAllByText(/ranga dowodu/i).length).toBeGreaterThan(0);
  expect(screen.getByText(/upstream_timeout/)).toBeTruthy();
  expect(screen.getByText("ragger_exp_600")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /chunk-small/i }));
  expect(
    await screen.findByText("Treść fragmentu laboratoryjnego"),
  ).toBeTruthy();
  await waitFor(() => {
    expect(fetch).toHaveBeenCalledWith(
      "/v1/chunks/chunk-small",
      expect.anything(),
    );
  });
});

it("shows the API error when chunk content cannot be loaded", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({ error: "not_found", detail: "brak chunka" }),
          {
            status: 404,
          },
        ),
      ),
    ),
  );
  render(<LabPage />);
  await loadRun(LAB_FIXTURE);
  fireEvent.click(
    await screen.findByRole("button", { name: /table_lookup-example-001/i }),
  );
  fireEvent.click(screen.getByRole("button", { name: /chunk-small/i }));
  expect(
    await screen.findByText(/brak chunka|HTTP 404|not_found/i),
  ).toBeTruthy();
  expect(screen.queryByText("Treść fragmentu laboratoryjnego")).toBeNull();
});
