import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function stubHealth() {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
}

it("shows pending while health is loading", () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})),
  );
  render(<App />);
  expect(screen.getByText(/Sprawdzanie backendu/)).toBeTruthy();
});

it("reports a healthy backend", async () => {
  stubHealth();
  render(<App />);
  expect(await screen.findByText(/tryb lokalny/)).toBeTruthy();
});

it.each([
  () => Promise.reject(new Error("offline")),
  () => Promise.resolve(new Response("error", { status: 503 })),
  () => Promise.resolve(new Response(JSON.stringify({ status: "bad" }))),
  () => Promise.resolve(new Response("not json")),
])(
  "shows unavailable when health cannot be confirmed (%#)",
  async (response) => {
    vi.stubGlobal("fetch", vi.fn(response));
    render(<App />);
    expect(await screen.findByText(/niedostępny/)).toBeTruthy();
  },
);

it("runs search against /v1/search (SSE) and shows stage ranks", async () => {
  const sseBody = [
    "event: stage",
    'data: {"stage":"bm25_knn","elapsed_ms":1,"candidates":1}',
    "",
    "",
    "event: result",
    'data: {"trace_id":"tr_test","query_class":"retrieve","abstain":false,"degraded":[],"results":[{"rank":1,"chunk_id":"chk_a","doc_id":"doc_a","title":"Mock","page":4,"text":"Fragment testowy","score":0.9,"source":{"label":"Mock, s. 4"},"stages":{"bm25":{"rank":1,"score":10},"knn":{"rank":2,"score":0.8},"rrf":{"rank":1,"score":0.03}}}],"timings_ms":{"total":50}}',
    "",
    "",
  ].join("\n");

  const fetchMock = vi.fn((input: RequestInfo, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.url;
    if (url === "/health") {
      return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
    }
    if (url === "/v1/search" && init?.method === "POST") {
      return Promise.resolve(
        new Response(sseBody, {
          headers: { "Content-Type": "text/event-stream" },
        }),
      );
    }
    return Promise.reject(new Error(`unexpected ${url}`));
  });
  vi.stubGlobal("fetch", fetchMock);

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  fireEvent.click(screen.getByRole("button", { name: /Szukaj/i }));

  await waitFor(() => {
    expect(screen.getByText("Fragment testowy")).toBeTruthy();
  });
  expect(screen.getByText(/BM25: #1/)).toBeTruthy();
  expect(screen.getByText(/bm25_knn/)).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith(
    "/v1/search",
    expect.objectContaining({
      method: "POST",
      headers: expect.objectContaining({
        Accept: "text/event-stream",
      }),
    }),
  );
});
