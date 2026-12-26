import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import {
  readSearchFeedback,
  SEARCH_FEEDBACK_STORAGE_KEY,
} from "./features/search/searchFeedbackStorage";
import { DIAGNOSTIC_PREF_KEY } from "./features/search/searchLabels";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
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

function ingestSseFrame(
  event: "status" | "error",
  payload: Record<string, unknown>,
): string {
  return [`event: ${event}`, `data: ${JSON.stringify(payload)}`, "", ""].join(
    "\n",
  );
}

function ingestEventsResponse(payload: Record<string, unknown>): Response {
  return new Response(ingestSseFrame("status", payload), {
    headers: { "Content-Type": "text/event-stream" },
  });
}

function jobEventsUrl(jobId: string): string {
  return `/v1/jobs/${jobId}/events`;
}

function catalogListJson(items: unknown[] = []): Response {
  return new Response(JSON.stringify({ items }), { status: 200 });
}

function maybeCatalogList(
  url: string,
  init?: RequestInit,
): Response | undefined {
  const method = init?.method ?? "GET";
  if (method !== "GET") return undefined;
  if (url === "/v1/documents" || url.startsWith("/v1/documents?")) {
    return catalogListJson();
  }
  return undefined;
}

function maybeDocumentIngest(url: string): Response | undefined {
  const match = url.match(/^\/v1\/documents\/([^/]+)\/ingest$/);
  if (!match) return undefined;
  return new Response(
    JSON.stringify({
      doc_id: match[1],
      job_id: "job-ingest",
      status: "completed",
      trace: {
        steps: [
          {
            stage: "parsing",
            duration_ms: 12,
            metrics: { pages: 1, tables: 0, chunks: null },
            warnings: [],
          },
        ],
      },
    }),
    { status: 200 },
  );
}

function maybeDocumentsRead(
  url: string,
  init?: RequestInit,
): Response | undefined {
  return maybeCatalogList(url, init) ?? maybeDocumentIngest(url);
}

const mockConversationId = "conv-mock-1";

function maybeConversations(
  url: string,
  init?: RequestInit,
): Response | undefined {
  const method = init?.method ?? "GET";
  if (url === "/v1/conversations" && method === "GET") {
    return new Response(JSON.stringify({ items: [] }), { status: 200 });
  }
  if (url === "/v1/conversations" && method === "POST") {
    return new Response(
      JSON.stringify({ conversation_id: mockConversationId }),
      { status: 201 },
    );
  }
  const detailMatch = url.match(/^\/v1\/conversations\/([^/]+)$/);
  if (detailMatch && method === "GET") {
    return new Response(
      JSON.stringify({
        conversation: {
          conversation_id: detailMatch[1],
          title: "Pytanie",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
          turns: 1,
        },
        items: [
          {
            seq: 1,
            question: "ile kosztuje wypłata z bankomatu za granicą",
            answer: "Nie wiem.",
            abstain: true,
            trace_id: "tr_ans",
            created_at: "2026-01-01T00:00:00Z",
          },
        ],
      }),
      { status: 200 },
    );
  }
  if (detailMatch && method === "DELETE") {
    return new Response(null, { status: 204 });
  }
  return undefined;
}

function routeOptionalApi(
  url: string,
  init?: RequestInit,
): Response | undefined {
  return maybeDocumentsRead(url, init) ?? maybeConversations(url, init);
}

async function goToDocuments() {
  fireEvent.click(screen.getByRole("button", { name: "Sekcja Dokumenty" }));
  await screen.findByRole("heading", { name: /Dokumenty/i });
}

async function goToSearch() {
  fireEvent.click(screen.getByRole("button", { name: "Sekcja Search" }));
  await screen.findByRole("heading", { name: /Search/i });
}

async function goToAnswer() {
  fireEvent.click(screen.getByRole("button", { name: "Sekcja Answer" }));
  await screen.findByRole("heading", { name: /Answer/i });
}

async function goToQuality() {
  fireEvent.click(screen.getByRole("button", { name: "Sekcja Jakość" }));
  await screen.findByRole("heading", { name: /Jakość/i });
}

it("opens Laboratorium from the main navigation", async () => {
  stubHealth();
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Sekcja Laboratorium" }));
  expect(
    await screen.findByRole("heading", { name: /Laboratorium/i }),
  ).toBeTruthy();
});

const jobStatuses = new Map<string, Record<string, unknown>>();

beforeEach(() => {
  jobStatuses.clear();
  localStorage.clear();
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
    'data: {"stage":"gemini_decisions","elapsed_ms":388,"candidates":11}',
    "",
    "",
    "event: stage",
    'data: {"stage":"rerank","elapsed_ms":210,"candidates":1}',
    "",
    "",
    "event: result",
    'data: {"trace_id":"tr_test","query_class":"retrieve","abstain":false,"degraded":[],"results":[{"rank":1,"chunk_id":"chk_a","doc_id":"doc_a","title":"Mock","page":4,"text":"Fragment testowy","score":0.9,"source":{"label":"Mock, s. 4"},"stages":{"bm25":{"rank":1,"score":10},"knn":{"rank":2,"score":0.8},"rrf":{"rank":1,"score":0.03},"gemini_decisions":{"p_yes":0.97},"rerank":{"rank":1,"score":0.91}}}],"timings_ms":{"bm25_knn":41,"rrf":3,"gemini_decisions":388,"rerank":210,"total":642}}',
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
        query: string;
      };
      expect(body.top_k).toBe(5);
      expect(body).not.toHaveProperty("include_stages");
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
  expect(
    screen.getByRole("list", { name: /Etapy rankingu dla wyniku #1/ }),
  ).toBeTruthy();
  expect(screen.getAllByText("BM25").length).toBeGreaterThan(0);
  expect(screen.getByText(/#1 \(10\.0\)/)).toBeTruthy();
  expect(screen.getByText(/Jak to znaleziono/)).toBeTruthy();
  const funnel = screen.getByText(/Jak to znaleziono/).closest("details");
  expect(funnel?.open).toBe(false);
  fireEvent.click(screen.getByText(/Jak to znaleziono/));
  expect(funnel?.open).toBe(true);
  expect(screen.getByRole("rowheader", { name: /Gemini/i })).toBeTruthy();
});

it("shows IDX-07 trace tables when diagnostic mode requests debug=true", async () => {
  localStorage.setItem(DIAGNOSTIC_PREF_KEY, "1");
  const trace = {
    bm25: [{ chunk_id: "chk_a", rank: 1, score: 10 }],
    knn: [{ chunk_id: "chk_a", rank: 2, score: 0.8 }],
    rrf: [{ chunk_id: "chk_a", rank: 1, score: 0.03 }],
    gemini_decisions: [
      { chunk_id: "chk_a", rank: 1, score: 0.03, p_yes: 0.97 },
    ],
    rerank: [{ chunk_id: "chk_a", rank: 1, score: 0.91 }],
    rerank_skipped: false,
  };
  const sseBody = [
    "event: result",
    `data: ${JSON.stringify({
      trace_id: "tr_dbg",
      query_class: "retrieve",
      abstain: false,
      degraded: [],
      results: [
        {
          rank: 1,
          chunk_id: "chk_a",
          doc_id: "doc_a",
          title: "Mock",
          page: 1,
          text: "x",
          score: 0.9,
          source: { label: "Mock" },
          stages: {
            bm25: { rank: 1, score: 10 },
            knn: { rank: 2, score: 0.8 },
            rrf: { rank: 1, score: 0.03 },
          },
        },
      ],
      timings_ms: {},
      trace,
    })}`,
    "",
    "",
  ].join("\n");

  const fetchMock = vi.fn((input: RequestInfo, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.url;
    if (url === "/health") {
      return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
    }
    if (url.includes("/v1/search") && init?.method === "POST") {
      expect(url).toContain("debug=true");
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
    expect(screen.getByText(/Kandydaci na kolejnych etapach/)).toBeTruthy();
  });
  const stageDetails = Array.from(document.querySelectorAll("details")).find(
    (el) => {
      const text = el.querySelector("summary")?.textContent ?? "";
      return text.includes("BM25 ‖ kNN") && text.includes("(1)");
    },
  );
  expect(stageDetails).toBeTruthy();
  fireEvent.click(stageDetails!.querySelector("summary")!);
  expect(screen.getAllByText("chk_a").length).toBeGreaterThan(0);
});

it("stores search thumbs feedback in localStorage (UI-05)", async () => {
  const sseBody = [
    "event: result",
    'data: {"trace_id":"tr_fb","query_class":"retrieve","abstain":false,"degraded":[],"results":[],"timings_ms":{}}',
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
  await screen.findByText(/trace_id: tr_fb/);

  fireEvent.click(screen.getByRole("button", { name: "Przydatne (👍)" }));
  expect(readSearchFeedback("tr_fb")).toBe("up");
  expect(localStorage.getItem(SEARCH_FEEDBACK_STORAGE_KEY)).toMatch(/tr_fb/);
  expect(screen.getByText(/Zapisano 👍/)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Nieprzydatne (👎)" }));
  expect(readSearchFeedback("tr_fb")).toBe("down");
  expect(screen.getByText(/Zapisano 👎/)).toBeTruthy();
});

it("shows Langfuse trace link on Search when configured (UI-05)", async () => {
  vi.stubEnv("VITE_LANGFUSE_PUBLIC_KEY", "pk-lf-ui05");
  vi.stubEnv("VITE_LANGFUSE_BASE_URL", "https://cloud.langfuse.com");
  const sseBody = [
    "event: result",
    'data: {"trace_id":"tr_lf_search","query_class":"retrieve","abstain":false,"degraded":[],"results":[],"timings_ms":{}}',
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
              "X-Trace-Id": "tr_lf_search",
            },
          }),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  await goToSearch();
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", { name: /Szukaj/i }),
  );
  const link = await screen.findByRole("link", { name: "Otwórz w Langfuse" });
  expect(link.getAttribute("href")).toBe(
    "https://cloud.langfuse.com/trace/tr_lf_search",
  );
});

it("shows Langfuse trace link on Answer when configured (UI-05)", async () => {
  vi.stubEnv("VITE_LANGFUSE_PUBLIC_KEY", "pk-lf-ui05");
  vi.stubEnv("VITE_LANGFUSE_BASE_URL", "https://cloud.langfuse.com");
  const fragments = {
    trace_id: "tr_lf_ans",
    query_class: "retrieve",
    abstain: true,
    degraded: [],
    results: [],
    timings_ms: {},
  };
  const sseBody = [
    "event: fragments",
    `data: ${JSON.stringify(fragments)}`,
    "",
    "event: answer",
    'data: {"text":"Nie wiem.","abstain":true,"stub":true}',
    "",
    "event: done",
    'data: {"trace_id":"tr_lf_ans"}',
    "",
    "",
  ].join("\n");
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const optional = routeOptionalApi(url, init);
      if (optional) return Promise.resolve(optional);
      if (url === "/v1/answer" && init?.method === "POST") {
        return Promise.resolve(
          new Response(sseBody, {
            headers: {
              "Content-Type": "text/event-stream",
              "X-Trace-Id": "tr_lf_ans",
            },
          }),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  await goToAnswer();
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", {
      name: /Odpowiedz/i,
    }),
  );
  expect(await screen.findByText("Nie wiem.")).toBeTruthy();
  await waitFor(() => {
    const links = screen.getAllByRole("link", { name: "Otwórz w Langfuse" });
    expect(
      links.some(
        (node) =>
          node.getAttribute("href") ===
          "https://cloud.langfuse.com/trace/tr_lf_ans",
      ),
    ).toBe(true);
  });
});

it("saves golden playground draft after search (UI-05)", async () => {
  const { readGoldenPlaygroundDrafts } =
    await import("./features/golden/goldenPlaygroundDraftStorage");
  const sseBody = [
    "event: result",
    'data: {"trace_id":"tr_gold","query_class":"retrieve","abstain":false,"degraded":[],"results":[{"rank":1,"chunk_id":"chk_g","doc_id":"doc_g","title":"T","page":2,"text":"Cytat na golden","score":0.9,"source":{"label":"T, s. 2"}}],"timings_ms":{}}',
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
  await screen.findByText(/Ocena wyników \/ Dodaj do golden setu/);

  fireEvent.click(screen.getByRole("button", { name: "Zapisz szkic" }));
  const rows = readGoldenPlaygroundDrafts();
  expect(rows.some((r) => r.trace_id === "tr_gold")).toBe(true);
});

it("shows smoke hit@k on Quality tab when report is bundled", async () => {
  stubHealth();
  render(<App />);
  await screen.findByText(/tryb lokalny/);
  await goToQuality();
  if (screen.queryByText(/Brak raportu smoke/)) {
    expect(screen.getByText(/Brak raportu smoke/)).toBeTruthy();
    return;
  }
  expect(screen.getByText(/Smoke 1% · hit@k/)).toBeTruthy();
  expect(screen.getByRole("columnheader", { name: "hit@10" })).toBeTruthy();
  expect(screen.getAllByText(/100%/).length).toBeGreaterThan(0);
  fireEvent.click(
    screen.getByRole("button", { name: /Porównaj vs baseline/i }),
  );
  expect(screen.getByText(/Werdykt QA-08/)).toBeTruthy();
  expect(screen.getByText("PASS")).toBeTruthy();
});

it("runs answer stub via /v1/answer (SSE) on Answer tab", async () => {
  const fragments = {
    trace_id: "tr_ans",
    query_class: "retrieve",
    abstain: true,
    degraded: [],
    results: [],
    timings_ms: {},
  };
  const sseBody = [
    "event: fragments",
    `data: ${JSON.stringify(fragments)}`,
    "",
    "event: answer",
    'data: {"text":"Nie wiem.","abstain":true,"stub":true}',
    "",
    "event: done",
    'data: {"trace_id":"tr_ans"}',
    "",
    "",
  ].join("\n");

  const fetchMock = vi.fn((input: RequestInfo, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.url;
    if (url === "/health") {
      return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
    }
    const optional = routeOptionalApi(url, init);
    if (optional) return Promise.resolve(optional);
    if (url === "/v1/answer" && init?.method === "POST") {
      const body = JSON.parse(String(init.body)) as {
        query: string;
        top_k: number;
        conversation_id?: string;
      };
      expect(body.query).toContain("bankomatu");
      expect(body.top_k).toBe(5);
      expect(body.conversation_id).toBe(mockConversationId);
      return Promise.resolve(
        new Response(sseBody, {
          headers: {
            "Content-Type": "text/event-stream",
            "X-Trace-Id": "tr_ans",
          },
        }),
      );
    }
    return Promise.reject(new Error(`unexpected ${url}`));
  });
  vi.stubGlobal("fetch", fetchMock);

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  await goToAnswer();
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", {
      name: /Odpowiedz/i,
    }),
  );

  expect(await screen.findByText("Nie wiem.")).toBeTruthy();
  expect(screen.getAllByText(/tr_ans/).length).toBeGreaterThan(0);
});

it("links answer citations [n] to source fragments", async () => {
  const fragment = {
    rank: 1,
    chunk_id: "chk-1",
    doc_id: "doc-1",
    title: "Mock",
    page: 2,
    text: "Fragment do cytatu.",
    score: 0.91,
    source: { label: "Mock, s. 2" },
  };
  const fragments = {
    trace_id: "tr_cite",
    query_class: "retrieve",
    abstain: false,
    degraded: [],
    results: [fragment],
    timings_ms: {},
  };
  const answerPayload = {
    text: "Odpowiedź na podstawie dokumentu [1].",
    abstain: false,
    sources: [
      {
        citation: 1,
        chunk_id: "chk-1",
        doc_id: "doc-1",
        title: "Mock",
        page: 2,
      },
    ],
  };
  const sseBody = [
    "event: fragments",
    `data: ${JSON.stringify(fragments)}`,
    "",
    "event: answer",
    `data: ${JSON.stringify(answerPayload)}`,
    "",
    "event: done",
    'data: {"trace_id":"tr_cite"}',
    "",
    "",
  ].join("\n");

  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const optional = routeOptionalApi(url, init);
      if (optional) return Promise.resolve(optional);
      if (url === "/v1/answer" && init?.method === "POST") {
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
  await goToAnswer();
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", {
      name: /Odpowiedz/i,
    }),
  );
  expect((await screen.findAllByText(/dokumentu/)).length).toBeGreaterThan(0);
  const cite = screen.getAllByRole("button", { name: /Źródło \[1\]/ })[0]!;
  fireEvent.click(cite);
  expect(document.getElementById("answer-source-1")).toBeTruthy();
  expect(screen.getByText("Fragment do cytatu.")).toBeTruthy();
});

it("shows answer error panel on 503", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const optional = routeOptionalApi(url, init);
      if (optional) return Promise.resolve(optional);
      if (url === "/v1/answer" && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              error: "index_unavailable",
              trace_id: "tr_fail",
            }),
            { status: 503, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  await goToAnswer();
  fireEvent.click(
    within(screen.getByRole("main")).getByRole("button", {
      name: /Odpowiedz/i,
    }),
  );
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toMatch(/index_unavailable|retrievalu/i);
  expect(alert.textContent).toMatch(/spróbuj ponownie/i);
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

it("uploads PDF and completes ingest via SSE without 409 alert", async () => {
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
  jobStatuses.set("job-1", jobStatus);
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const catalog = maybeDocumentsRead(url, init);
      if (catalog) return Promise.resolve(catalog);
      if (url === jobEventsUrl("job-1")) {
        return Promise.resolve(ingestEventsResponse(jobStatus));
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
  await goToDocuments();
  const input = document.getElementById(
    "ingest-upload-files",
  ) as HTMLInputElement;
  const file = new File(["%PDF"], "test.pdf", { type: "application/pdf" });
  await waitFor(() => {
    fireEvent.change(input, { target: { files: [file] } });
  });

  expect(await screen.findByText(/Docling \(parsowanie\)/)).toBeTruthy();
  expect(
    await screen.findByRole("list", { name: "Lista chunków" }),
  ).toBeTruthy();
  expect(await screen.findByText("chunk body")).toBeTruthy();
  expect(screen.queryByText(/jeszcze gotowy/i)).toBeNull();
  expect(screen.getAllByRole("progressbar").length).toBeGreaterThan(0);
  expect(screen.getByLabelText("Etapy ingestu")).toBeTruthy();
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

  jobStatuses.set("job-scope", jobStatus);
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const catalog = maybeDocumentsRead(url, init);
      if (catalog) return Promise.resolve(catalog);
      if (url === jobEventsUrl("job-scope")) {
        return Promise.resolve(ingestEventsResponse(jobStatus));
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
  await goToDocuments();
  const uploadInput = document.getElementById(
    "ingest-upload-files",
  ) as HTMLInputElement;
  fireEvent.change(uploadInput, {
    target: {
      files: [new File(["%PDF"], "scope.pdf", { type: "application/pdf" })],
    },
  });
  await screen.findByRole("button", { name: /Pokaż chunki/i });
  await goToSearch();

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

function chunksJson(docId: string, text: string): Response {
  return new Response(
    JSON.stringify({
      doc_id: docId,
      items: [
        {
          chunk_id: docId,
          doc_id: docId,
          title: docId,
          page: 1,
          page_end: null,
          section: null,
          path: "/",
          kind: "text",
          text,
          content_hash: "h",
          owner_id: "o",
          group_ids: [],
        },
      ],
      next_offset: null,
    }),
  );
}

/** Two uploads that complete over SSE: "slow" first (auto-loaded), then "fast". */
function stubSlowAndFastUploads({
  slowChunks,
  fastJobGate,
}: {
  slowChunks: Promise<Response>;
  fastJobGate: Promise<void>;
}) {
  const requestedChunks: string[] = [];
  const completed = (docId: string, jobId: string) => ({
    job_id: jobId,
    batch_id: "batch-race",
    doc_id: docId,
    status: "completed",
    chunks_count: 1,
    error_code: null,
    created_at: "t",
    updated_at: "t",
    filename: `${docId}.pdf`,
  });
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const catalog = maybeDocumentsRead(url, init);
      if (catalog) return Promise.resolve(catalog);
      if (url === jobEventsUrl("job-slow")) {
        return Promise.resolve(
          ingestEventsResponse(completed("doc-slow", "job-slow")),
        );
      }
      if (url === jobEventsUrl("job-fast")) {
        return fastJobGate.then(() =>
          ingestEventsResponse(completed("doc-fast", "job-fast")),
        );
      }
      if (url === "/v1/documents" && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              batch_id: "batch-race",
              items: ["slow", "fast"].map((name) => ({
                filename: `${name}.pdf`,
                status: "queued",
                doc_id: `doc-${name}`,
                job_id: `job-${name}`,
              })),
            }),
            { status: 202 },
          ),
        );
      }
      const chunks = url.match(/^\/v1\/documents\/([^/]+)\/chunks/);
      if (chunks) {
        requestedChunks.push(chunks[1]!);
        return chunks[1] === "doc-slow"
          ? slowChunks
          : Promise.resolve(chunksJson("doc-fast", "fresh fast chunks"));
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  return requestedChunks;
}

async function uploadSlowAndFast() {
  render(<App />);
  await screen.findByText(/tryb lokalny/);
  await goToDocuments();
  const uploadInput = document.getElementById(
    "ingest-upload-files",
  ) as HTMLInputElement;
  fireEvent.change(uploadInput, {
    target: {
      files: [
        new File(["%PDF"], "slow.pdf", { type: "application/pdf" }),
        new File(["%PDF"], "fast.pdf", { type: "application/pdf" }),
      ],
    },
  });
}

const showChunksButtons = () =>
  screen.queryAllByRole("button", { name: /Pokaż chunki/i });

it("ignores stale chunk response after switching documents", async () => {
  let resolveSlowChunks!: (value: Response) => void;
  const slowChunks = new Promise<Response>((resolve) => {
    resolveSlowChunks = resolve;
  });
  let completeFastJob!: () => void;
  const fastJobGate = new Promise<void>((resolve) => {
    completeFastJob = resolve;
  });
  const requestedChunks = stubSlowAndFastUploads({ slowChunks, fastJobGate });

  await uploadSlowAndFast();
  // The slow document's request must be in flight before switching away.
  await waitFor(() => expect(requestedChunks).toEqual(["doc-slow"]));
  completeFastJob();
  await waitFor(() => expect(showChunksButtons()).toHaveLength(2));
  fireEvent.click(showChunksButtons()[1]!);
  expect(await screen.findByText("fresh fast chunks")).toBeTruthy();

  const slowResponse = chunksJson("doc-slow", "stale slow chunks");
  const readJson = slowResponse.json.bind(slowResponse);
  const slowBodyRead = new Promise<void>((done) => {
    slowResponse.json = async () => {
      const body: unknown = await readJson();
      done();
      return body;
    };
  });
  // Assert only after the app has consumed the late response.
  await act(async () => {
    resolveSlowChunks(slowResponse);
    await slowBodyRead;
    await new Promise((resolve) => setTimeout(resolve, 0));
  });

  expect(screen.queryByText("stale slow chunks")).toBeNull();
  expect(screen.getByRole("list", { name: "Lista chunków" })).toBeTruthy();
  expect(screen.getByText("fresh fast chunks")).toBeTruthy();
});

it("keeps the clicked document when auto-load is still pending", async () => {
  const requestedChunks = stubSlowAndFastUploads({
    slowChunks: new Promise<Response>(() => {}),
    fastJobGate: Promise.resolve(),
  });
  // Click as soon as the DOM shows the buttons, before React runs the
  // passive effect that auto-loads the first completed document.
  const clicked = new Promise<void>((done) => {
    const observer = new MutationObserver(() => {
      const buttons = showChunksButtons();
      if (buttons.length < 2) return;
      observer.disconnect();
      fireEvent.click(buttons[1]!);
      done();
    });
    observer.observe(document.body, { subtree: true, childList: true });
  });

  await uploadSlowAndFast();
  await clicked;

  expect(await screen.findByText("fresh fast chunks")).toBeTruthy();
  expect(requestedChunks).toEqual(["doc-fast"]);
});

it("shows per-row stream error on contract SSE error", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const catalog = maybeDocumentsRead(url, init);
      if (catalog) return Promise.resolve(catalog);
      if (url === jobEventsUrl("j")) {
        return Promise.resolve(
          new Response(
            ingestSseFrame("error", {
              error: "parse_failed",
              detail: "SSE ingest fail",
            }),
            { headers: { "Content-Type": "text/event-stream" } },
          ),
        );
      }
      if (url === "/v1/documents" && init?.method === "POST") {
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
  await goToDocuments();
  const input = document.getElementById(
    "ingest-upload-files",
  ) as HTMLInputElement;
  fireEvent.change(input, {
    target: {
      files: [new File(["%PDF"], "x.pdf", { type: "application/pdf" })],
    },
  });
  expect(await screen.findByText(/SSE ingest fail/)).toBeTruthy();
});

it("shows index_unavailable on failed ingest job", async () => {
  const failedStatus = {
    job_id: "j",
    batch_id: "b",
    doc_id: "d",
    status: "failed",
    chunks_count: 0,
    error_code: "index_unavailable",
    created_at: "",
    updated_at: "",
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const catalog = maybeDocumentsRead(url, init);
      if (catalog) return Promise.resolve(catalog);
      if (url === jobEventsUrl("j")) {
        return Promise.resolve(ingestEventsResponse(failedStatus));
      }
      if (url === "/v1/documents" && init?.method === "POST") {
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
  await goToDocuments();
  const input = document.getElementById(
    "ingest-upload-files",
  ) as HTMLInputElement;
  fireEvent.change(input, {
    target: {
      files: [new File(["%PDF"], "bad.pdf", { type: "application/pdf" })],
    },
  });
  expect(await screen.findByText(/Indeks niedostępny \(503\)/)).toBeTruthy();
});

function catalogSummary(docId: string, title: string, groupIds: string[] = []) {
  return {
    document: {
      doc_id: docId,
      filename: `${docId}.pdf`,
      title,
      content_hash: "a".repeat(64),
      owner_id: "local",
      group_ids: groupIds,
      storage_key: `docs/${docId}.pdf`,
      created_at: "2026-11-30T12:00:00Z",
      deleted_at: null,
    },
    ingest_status: "completed",
    job_id: `job-${docId}`,
    version: 1,
  };
}

it("filters catalog by my and group and shows the empty state", async () => {
  const requested: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "/health") {
        return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
      }
      const method = init?.method ?? "GET";
      if (
        method === "GET" &&
        (url === "/v1/documents" || url.startsWith("/v1/documents?"))
      ) {
        requested.push(url);
        const target = new URL(url, "http://local.test").searchParams.get(
          "target",
        );
        if (target === "my") {
          return Promise.resolve(
            catalogListJson([catalogSummary("doc-my", "Prywatny regulamin")]),
          );
        }
        if (target === "group") {
          return Promise.resolve(catalogListJson([]));
        }
        return Promise.resolve(
          catalogListJson([
            catalogSummary("doc-my", "Prywatny regulamin"),
            catalogSummary("doc-hr", "Regulamin HR", ["g-hr"]),
          ]),
        );
      }
      const ingest = maybeDocumentIngest(url);
      if (ingest) return Promise.resolve(ingest);
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );

  render(<App />);
  await screen.findByText(/tryb lokalny/);
  await goToDocuments();
  expect(await screen.findByText("Prywatny regulamin")).toBeTruthy();
  expect(screen.getByText("Regulamin HR")).toBeTruthy();

  const catalogScope = screen.getByRole("radiogroup", {
    name: "Zakres listy katalogu",
  });
  fireEvent.click(
    within(catalogScope).getByRole("radio", { name: /mój katalog/i }),
  );
  await waitFor(() => {
    expect(requested.some((url) => url.includes("target=my"))).toBe(true);
    expect(screen.queryByText("Regulamin HR")).toBeNull();
  });
  expect(screen.getByText("Prywatny regulamin")).toBeTruthy();

  fireEvent.click(
    within(catalogScope).getByRole("radio", { name: /dokumenty grup/i }),
  );
  await waitFor(() => {
    expect(requested.some((url) => url.includes("target=group"))).toBe(true);
    expect(screen.queryByText("Prywatny regulamin")).toBeNull();
  });
  expect(
    screen.getByText("Brak dokumentów — wgraj PDF lub DOCX powyżej."),
  ).toBeTruthy();
});
