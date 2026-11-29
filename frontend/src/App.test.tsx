import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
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

type EsListener = (ev: Event) => void;

class MockEventSource {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSED = 2;
  readyState = MockEventSource.OPEN;
  url: string;
  private listeners = new Map<string, EsListener[]>();
  close = vi.fn(() => {
    this.readyState = MockEventSource.CLOSED;
  });

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }

  static instances: MockEventSource[] = [];

  addEventListener(type: string, fn: EsListener) {
    const list = this.listeners.get(type) ?? [];
    list.push(fn);
    this.listeners.set(type, list);
  }

  removeEventListener(type: string, fn: EsListener) {
    const list = this.listeners.get(type) ?? [];
    this.listeners.set(
      type,
      list.filter((item) => item !== fn),
    );
  }

  emit(type: string, ev: Event) {
    for (const fn of this.listeners.get(type) ?? []) fn(ev);
  }
}

beforeEach(() => {
  MockEventSource.instances = [];
});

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
    expect((await screen.findAllByText(/niedostępny/)).length).toBeGreaterThan(
      0,
    );
  },
);

it("runs search against /v1/search (SSE) and shows stage ranks", async () => {
  const sseBody = [
    "event: stage",
    'data: {"stage":"bm25_knn","elapsed_ms":41,"candidates":30}',
    "",
    "",
    "event: stage",
    'data: {"stage":"rrf","elapsed_ms":3,"candidates":30}',
    "",
    "",
    "event: stage",
    'data: {"stage":"drex","elapsed_ms":388,"candidates":11}',
    "",
    "",
    "event: stage",
    'data: {"stage":"rerank","elapsed_ms":210,"candidates":1}',
    "",
    "",
    "event: result",
    'data: {"trace_id":"tr_test","query_class":"retrieve","abstain":false,"degraded":[],"results":[{"rank":1,"chunk_id":"chk_a","doc_id":"doc_a","title":"Mock","page":4,"text":"Fragment testowy","score":0.9,"source":{"label":"Mock, s. 4"},"stages":{"bm25":{"rank":1,"score":10},"knn":{"rank":2,"score":0.8},"rrf":{"rank":1,"score":0.03},"drex":{"p_yes":0.97},"rerank":{"rank":1,"score":0.91}}}],"timings_ms":{"bm25_knn":41,"rrf":3,"drex":388,"rerank":210,"total":642}}',
    "",
    "",
  ].join("\n");

  const fetchMock = vi.fn((input: RequestInfo, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.url;
    if (url === "/health") {
      return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
    }
    if (url === "/v1/search" && init?.method === "POST") {
      const body = JSON.parse(String(init.body)) as {
        top_k: number;
        include_stages: boolean;
        query: string;
      };
      expect(body.top_k).toBe(5);
      expect(body.include_stages).toBe(true);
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
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", { name: /Szukaj/i }),
  );

  await waitFor(() => {
    expect(screen.getByText("Fragment testowy")).toBeTruthy();
  });
  expect(screen.getByText(/BM25 #1/)).toBeTruthy();
  expect(screen.getByText(/Jak to znaleziono/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /pokaż lejek/i }));
  expect(screen.getByRole("rowheader", { name: /Drex Max/i })).toBeTruthy();
});

it("shows abstain message and degraded flags", async () => {
  const sseBody = [
    "event: result",
    'data: {"trace_id":"tr_cl","query_class":"clarify","abstain":true,"message":"Doprecyzuj kwotę","degraded":["embedding_unavailable"],"results":[],"timings_ms":{}}',
    "",
    "",
  ].join("\n");
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/search") {
        return Promise.resolve(
          new Response(sseBody, {
            headers: { "Content-Type": "text/event-stream" },
          }),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  render(<App />);
  await screen.findByText(/tryb lokalny/);
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", { name: /Szukaj/i }),
  );
  expect(
    (await screen.findAllByText(/Doprecyzuj kwotę/)).length,
  ).toBeGreaterThan(0);
  expect(screen.getByText(/Tryb awaryjny rankingu/)).toBeTruthy();
});

it("shows API-11 unavailable on search 404", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/search") {
        return Promise.resolve(
          new Response(JSON.stringify({ error: "not_found" }), {
            status: 404,
          }),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  render(<App />);
  await screen.findByText(/tryb lokalny/);
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", { name: /Szukaj/i }),
  );
  const alert = await screen.findByRole("alert");
  expect(alert.textContent ?? "").toMatch(/API-11/);
});

it("shows mock banner when X-Mock header is present", async () => {
  const sseBody = [
    "event: result",
    'data: {"trace_id":"mock_abc","query_class":"retrieve","abstain":false,"degraded":[],"results":[],"timings_ms":{}}',
    "",
    "",
  ].join("\n");
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/search") {
        return Promise.resolve(
          new Response(sseBody, {
            headers: {
              "Content-Type": "text/event-stream",
              "X-Mock": "1",
            },
          }),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  render(<App />);
  await screen.findByText(/tryb lokalny/);
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", { name: /Szukaj/i }),
  );
  expect(await screen.findByText(/Dane przykładowe \(mock\)/)).toBeTruthy();
});

it("renders XSS in fragments as plain text", async () => {
  const payload = '<img src=x onerror="alert(1)"><script>x</script>bezpieczny';
  const sseBody = [
    "event: result",
    `data: {"trace_id":"tr_x","query_class":"retrieve","abstain":false,"degraded":[],"results":[{"rank":1,"chunk_id":"c","doc_id":"d","title":"t","page":1,"text":${JSON.stringify(payload)},"score":1,"source":{"label":"L"}}],"timings_ms":{}}`,
    "",
    "",
  ].join("\n");
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/search") {
        return Promise.resolve(
          new Response(sseBody, {
            headers: { "Content-Type": "text/event-stream" },
          }),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  const { container } = render(<App />);
  await screen.findByText(/tryb lokalny/);
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", { name: /Szukaj/i }),
  );
  await screen.findByText(/bezpieczny/);
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelector("script")).toBeNull();
});

it("uploads PDF and completes ingest via EventSource without 409 alert", async () => {
  vi.stubGlobal("EventSource", MockEventSource);
  const jobStatus = {
    job_id: "job-1",
    batch_id: "batch-1",
    doc_id: "doc-1",
    status: "completed",
    chunks_count: 2,
    error_code: null,
    created_at: "t",
    updated_at: "t",
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/documents" && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              batch_id: "batch-1",
              items: [
                {
                  filename: "test.pdf",
                  status: "queued",
                  doc_id: "doc-1",
                  job_id: "job-1",
                },
              ],
            }),
            { status: 202 },
          ),
        );
      }
      if (url.startsWith("/v1/documents/doc-1/chunks")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              doc_id: "doc-1",
              items: [
                {
                  chunk_id: "c1",
                  doc_id: "doc-1",
                  title: "T",
                  page: 1,
                  page_end: null,
                  section: null,
                  path: "/p",
                  kind: "text",
                  text: "chunk body",
                  content_hash: "h",
                  owner_id: "o",
                  group_ids: [],
                },
              ],
              next_offset: null,
            }),
          ),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  const input = document.querySelector(
    'input[type="file"]',
  ) as HTMLInputElement;
  const file = new File(["%PDF"], "test.pdf", { type: "application/pdf" });
  await waitFor(() => {
    fireEvent.change(input, { target: { files: [file] } });
  });

  await waitFor(() => {
    expect(MockEventSource.instances.length).toBeGreaterThan(0);
  });
  const es = MockEventSource.instances[0]!;
  es.emit(
    "status",
    new MessageEvent("status", { data: JSON.stringify(jobStatus) }),
  );

  expect(await screen.findByText("chunk body")).toBeTruthy();
  expect(screen.queryByText(/jeszcze gotowy/i)).toBeNull();
  expect(es.close).toHaveBeenCalled();
});

it("omits scope in search by default and sends doc_ids when scoped", async () => {
  const sseBody = [
    "event: result",
    'data: {"trace_id":"tr_scope","query_class":"retrieve","abstain":false,"degraded":[],"results":[],"timings_ms":{}}',
    "",
    "",
  ].join("\n");
  const jobStatus = {
    job_id: "job-scope",
    batch_id: "batch-scope",
    doc_id: "doc-scope",
    status: "completed",
    chunks_count: 1,
    error_code: null,
    created_at: "t",
    updated_at: "t",
  };
  const searchBodies: Array<Record<string, unknown>> = [];

  vi.stubGlobal("EventSource", MockEventSource);
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/documents" && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              batch_id: "batch-scope",
              items: [
                {
                  filename: "scope.pdf",
                  status: "queued",
                  doc_id: "doc-scope",
                  job_id: "job-scope",
                },
              ],
            }),
            { status: 202 },
          ),
        );
      }
      if (url.startsWith("/v1/documents/doc-scope/chunks")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              doc_id: "doc-scope",
              items: [],
              next_offset: null,
            }),
          ),
        );
      }
      if (url === "/v1/search" && init?.method === "POST") {
        searchBodies.push(
          JSON.parse(String(init.body)) as Record<string, unknown>,
        );
        return Promise.resolve(
          new Response(sseBody, {
            headers: { "Content-Type": "text/event-stream" },
          }),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  const uploadInput = document.querySelector(
    'input[type="file"]',
  ) as HTMLInputElement;
  fireEvent.change(uploadInput, {
    target: {
      files: [new File(["%PDF"], "scope.pdf", { type: "application/pdf" })],
    },
  });
  await waitFor(() => expect(MockEventSource.instances[0]).toBeTruthy());
  MockEventSource.instances[0]!.emit(
    "status",
    new MessageEvent("status", { data: JSON.stringify(jobStatus) }),
  );
  await screen.findByRole("button", { name: /Pokaż chunki/i });

  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", { name: /Szukaj/i }),
  );
  await waitFor(() => expect(searchBodies.length).toBe(1));
  expect(searchBodies[0]?.scope).toBeUndefined();

  fireEvent.click(
    screen.getByRole("checkbox", { name: new RegExp("Szukaj tylko w", "i") }),
  );
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", { name: /Szukaj/i }),
  );
  await waitFor(() => expect(searchBodies.length).toBe(2));
  expect(searchBodies[1]?.scope).toEqual({ doc_ids: ["doc-scope"] });
});

it("ignores stale chunk response after switching documents", async () => {
  vi.stubGlobal("EventSource", MockEventSource);
  let resolveDoc1: ((value: Response) => void) | undefined;
  const doc1Chunks = new Promise<Response>((resolve) => {
    resolveDoc1 = resolve;
  });
  const slowChunksResponse = new Response(
    JSON.stringify({
      doc_id: "doc-slow",
      items: [
        {
          chunk_id: "slow",
          doc_id: "doc-slow",
          title: "Slow",
          page: 1,
          page_end: null,
          section: null,
          path: "/",
          kind: "text",
          text: "stale slow chunks",
          content_hash: "h",
          owner_id: "o",
          group_ids: [],
        },
      ],
      next_offset: null,
    }),
  );

  const completed = (docId: string, jobId: string, filename: string) => ({
    job_id: jobId,
    batch_id: "batch-race",
    doc_id: docId,
    status: "completed",
    chunks_count: 1,
    error_code: null,
    created_at: "t",
    updated_at: "t",
    filename,
  });

  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/documents") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              batch_id: "batch-race",
              items: [
                {
                  filename: "slow.pdf",
                  status: "queued",
                  doc_id: "doc-slow",
                  job_id: "job-slow",
                },
                {
                  filename: "fast.pdf",
                  status: "queued",
                  doc_id: "doc-fast",
                  job_id: "job-fast",
                },
              ],
            }),
            { status: 202 },
          ),
        );
      }
      if (url.startsWith("/v1/documents/doc-slow/chunks")) {
        return doc1Chunks;
      }
      if (url.startsWith("/v1/documents/doc-fast/chunks")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              doc_id: "doc-fast",
              items: [
                {
                  chunk_id: "fast",
                  doc_id: "doc-fast",
                  title: "Fast",
                  page: 1,
                  page_end: null,
                  section: null,
                  path: "/",
                  kind: "text",
                  text: "fresh fast chunks",
                  content_hash: "h2",
                  owner_id: "o",
                  group_ids: [],
                },
              ],
              next_offset: null,
            }),
          ),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  const uploadInput = document.querySelector(
    'input[type="file"]',
  ) as HTMLInputElement;
  fireEvent.change(uploadInput, {
    target: {
      files: [
        new File(["%PDF"], "slow.pdf", { type: "application/pdf" }),
        new File(["%PDF"], "fast.pdf", { type: "application/pdf" }),
      ],
    },
  });
  await waitFor(() => expect(MockEventSource.instances.length).toBe(2));
  MockEventSource.instances[0]!.emit(
    "status",
    new MessageEvent("status", {
      data: JSON.stringify(completed("doc-slow", "job-slow", "slow.pdf")),
    }),
  );
  MockEventSource.instances[1]!.emit(
    "status",
    new MessageEvent("status", {
      data: JSON.stringify(completed("doc-fast", "job-fast", "fast.pdf")),
    }),
  );
  const showButtons = await screen.findAllByRole("button", {
    name: /Pokaż chunki/i,
  });
  fireEvent.click(showButtons[1]!);
  expect(await screen.findByText("fresh fast chunks")).toBeTruthy();
  resolveDoc1?.(slowChunksResponse);
  await waitFor(() => {
    expect(screen.queryByText("stale slow chunks")).toBeNull();
  });
  expect(screen.getByText("fresh fast chunks")).toBeTruthy();
});

it("shows per-row stream error and closes EventSource on contract error", async () => {
  vi.stubGlobal("EventSource", MockEventSource);
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/documents") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              batch_id: "b",
              items: [
                {
                  filename: "x.pdf",
                  status: "queued",
                  doc_id: "d",
                  job_id: "j",
                },
              ],
            }),
            { status: 202 },
          ),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  render(<App />);
  await screen.findByText(/tryb lokalny/);
  const input = document.querySelector(
    'input[type="file"]',
  ) as HTMLInputElement;
  fireEvent.change(input, {
    target: {
      files: [new File(["%PDF"], "x.pdf", { type: "application/pdf" })],
    },
  });
  await waitFor(() => expect(MockEventSource.instances[0]).toBeTruthy());
  const es = MockEventSource.instances[0]!;
  es.emit(
    "error",
    new MessageEvent("error", {
      data: JSON.stringify({
        error: "parse_failed",
        detail: "SSE ingest fail",
      }),
    }),
  );
  expect(await screen.findByText(/SSE ingest fail/)).toBeTruthy();
  expect(es.close).toHaveBeenCalled();
});

it("shows index_unavailable on failed ingest job", async () => {
  vi.stubGlobal("EventSource", MockEventSource);
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      if (url === "/v1/documents") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              batch_id: "b",
              items: [
                {
                  filename: "bad.pdf",
                  status: "queued",
                  doc_id: "d",
                  job_id: "j",
                },
              ],
            }),
            { status: 202 },
          ),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  render(<App />);
  await screen.findByText(/tryb lokalny/);
  const input = document.querySelector(
    'input[type="file"]',
  ) as HTMLInputElement;
  fireEvent.change(input, {
    target: {
      files: [new File(["%PDF"], "bad.pdf", { type: "application/pdf" })],
    },
  });
  await waitFor(() => expect(MockEventSource.instances[0]).toBeTruthy());
  MockEventSource.instances[0]!.emit(
    "status",
    new MessageEvent("status", {
      data: JSON.stringify({
        job_id: "j",
        batch_id: "b",
        doc_id: "d",
        status: "failed",
        chunks_count: 0,
        error_code: "index_unavailable",
        created_at: "",
        updated_at: "",
      }),
    }),
  );
  expect(await screen.findByText(/Indeks niedostępny \(503\)/)).toBeTruthy();
});
