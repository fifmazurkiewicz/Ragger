import { afterEach, describe, expect, it, vi } from "vitest";
import {
  describeSearchHttpError,
  createConversation,
  deleteConversation,
  getDocumentChunks,
  getDocumentIngest,
  getConversation,
  listConversations,
  HttpError,
  listDocuments,
  purgeDocument,
  MAX_SSE_RECONNECT_ATTEMPTS,
  answerQuestion,
  streamAnswerQuestion,
  searchDocuments,
  replaceDocumentVersion,
  uploadDocuments,
  watchJobEvents,
} from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("describeSearchHttpError", () => {
  it("maps 404/405 to API-11 unavailable", () => {
    expect(describeSearchHttpError(404, null)).toMatch(/API-11/);
    expect(describeSearchHttpError(405, null)).toMatch(/API-11/);
  });

  it("maps 503 index_unavailable", () => {
    expect(
      describeSearchHttpError(503, {
        error: "index_unavailable",
        trace_id: "tr_x",
      }),
    ).toMatch(/Indeks wyszukiwania/);
  });

  it("uses user-facing messages for expired sessions and invalid API keys", () => {
    expect(describeSearchHttpError(401, { error: "invalid_session" })).toBe(
      "Sesja wygasła — zaloguj się ponownie.",
    );
    expect(describeSearchHttpError(401, { error: "invalid_api_key" })).toBe(
      "Brak dostępu do API (klucz nieprawidłowy).",
    );
  });
});

describe("conversation authentication errors", () => {
  it("does not expose the invalid_session code", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              error: "invalid_session",
              detail: "invalid_session",
            }),
            { status: 401, headers: { "X-Ragger-Session-Invalid": "1" } },
          ),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ error: "invalid_api_key" }), {
            status: 401,
          }),
        ),
    );

    await expect(listConversations()).rejects.toMatchObject({
      message: "Sesja wygasła — zaloguj się ponownie.",
    });
  });

  it("maps an expired session while deleting a conversation", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ error: "invalid_session" }), {
            status: 401,
            headers: { "X-Ragger-Session-Invalid": "1" },
          }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ error: "invalid_api_key" }), {
            status: 401,
          }),
        ),
    );

    await expect(deleteConversation("conversation-1")).rejects.toMatchObject({
      message: "Sesja wygasła — zaloguj się ponownie.",
    });
  });
});

describe("listDocuments", () => {
  it("GET /v1/documents with include_deleted", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo) => {
        const url = typeof input === "string" ? input : input.url;
        expect(url).toContain("include_deleted=true");
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), { status: 200 }),
        );
      }),
    );
    await listDocuments({ includeDeleted: true });
  });

  it("GET /v1/documents with target filter (ingest-api)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo) => {
        const url = typeof input === "string" ? input : input.url;
        expect(url).toContain("target=group");
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), { status: 200 }),
        );
      }),
    );
    await listDocuments({ target: "group" });
  });
});

describe("purgeDocument", () => {
  it("DELETE ?purge=true accepts 204 without body", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo) => {
        const url = typeof input === "string" ? input : input.url;
        expect(url).toContain("purge=true");
        return Promise.resolve(new Response(null, { status: 204 }));
      }),
    );
    await expect(purgeDocument("doc-x")).resolves.toBeUndefined();
  });
});

describe("replaceDocumentVersion", () => {
  it("accepts 202 queued with version", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((_input: RequestInfo, init?: RequestInit) => {
        expect(init?.method).toBe("PUT");
        return Promise.resolve(
          new Response(
            JSON.stringify({
              doc_id: "d1",
              status: "queued",
              job_id: "j2",
              version: 2,
              replaces_version: 1,
            }),
            { status: 202 },
          ),
        );
      }),
    );
    const data = await replaceDocumentVersion(
      "d1",
      new File(["x"], "a.pdf", { type: "application/pdf" }),
    );
    expect(data).toMatchObject({ status: "queued", version: 2 });
  });
});

describe("uploadDocuments", () => {
  it("accepts 202 with queued and rejected", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              batch_id: "b1",
              items: [
                {
                  filename: "a.pdf",
                  status: "queued",
                  doc_id: "d1",
                  job_id: "j1",
                },
                {
                  filename: "bad.pdf",
                  status: "rejected",
                  error: { error: "invalid_pdf", detail: "Nie PDF" },
                },
              ],
            }),
            { status: 202 },
          ),
        ),
      ),
    );
    const data = await uploadDocuments([new File(["x"], "a.pdf")]);
    expect(data.items).toHaveLength(2);
  });

  it("sends multipart target when provided (ingest-api R5)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_input: RequestInfo, init?: RequestInit) => {
        const body = init?.body;
        expect(body).toBeInstanceOf(FormData);
        const form = body as FormData;
        expect(form.get("target")).toBe(
          '{"kind":"group","group_ids":["pko-bp"]}',
        );
        return new Response(JSON.stringify({ batch_id: "b1", items: [] }), {
          status: 202,
        });
      }),
    );
    await uploadDocuments([new File(["x"], "a.pdf")], {
      target: '{"kind":"group","group_ids":["pko-bp"]}',
    });
  });

  it("sends Idempotency-Key when provided (API-03 prep)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((_input: RequestInfo, init?: RequestInit) => {
        expect(init?.headers).toMatchObject({
          "Idempotency-Key": "idem-upload-1",
        });
        return Promise.resolve(
          new Response(JSON.stringify({ batch_id: "b1", items: [] }), {
            status: 202,
          }),
        );
      }),
    );
    const data = await uploadDocuments([new File(["x"], "a.pdf")], {
      idempotencyKey: "idem-upload-1",
    });
    expect(data.idempotencyReplayed).toBe(false);
  });

  it("sets idempotencyReplayed from response header", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify({ batch_id: "b1", items: [] }), {
            status: 202,
            headers: { "Idempotency-Replayed": "true" },
          }),
        ),
      ),
    );
    const data = await uploadDocuments([new File(["x"], "a.pdf")]);
    expect(data.idempotencyReplayed).toBe(true);
  });

  it("surfaces 422 upload errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              error: "validation_error",
              detail: "Brak plików",
            }),
            { status: 422 },
          ),
        ),
      ),
    );
    await expect(uploadDocuments([])).rejects.toBeInstanceOf(HttpError);
  });
});

function sseResponse(body: string, status = 200): Response {
  return new Response(body, {
    status,
    headers: { "Content-Type": "text/event-stream" },
  });
}

function statusFrame(status: Record<string, unknown>): string {
  return ["event: status", `data: ${JSON.stringify(status)}`, "", ""].join(
    "\n",
  );
}

const completedStatus = {
  job_id: "job-1",
  batch_id: "b",
  doc_id: "d",
  status: "completed",
  chunks_count: 3,
  error_code: null,
  created_at: "",
  updated_at: "",
};

describe("watchJobEvents", () => {
  it("delivers terminal completed status from SSE", async () => {
    vi.useFakeTimers();
    const onStatus = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(sseResponse(statusFrame(completedStatus)))),
    );
    const stop = watchJobEvents("job-1", onStatus, vi.fn());
    await vi.waitUntil(() => onStatus.mock.calls.length > 0);
    expect(onStatus).toHaveBeenCalledWith(
      expect.objectContaining({ status: "completed" }),
    );
    stop();
    vi.useRealTimers();
  });

  it("surfaces contract error event", async () => {
    vi.useFakeTimers();
    const onError = vi.fn();
    const body = [
      "event: error",
      'data: {"error":"parse_failed","detail":"fail"}',
      "",
      "",
    ].join("\n");
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(sseResponse(body))),
    );
    const stop = watchJobEvents("job-1", vi.fn(), onError);
    await vi.waitUntil(() => onError.mock.calls.length > 0);
    expect(onError).toHaveBeenCalledWith("fail");
    stop();
    vi.useRealTimers();
  });

  it("reports missing job on HTTP 404", async () => {
    vi.useFakeTimers();
    const onError = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify({ error: "not_found", detail: "gone" }), {
            status: 404,
          }),
        ),
      ),
    );
    const stop = watchJobEvents("job-1", vi.fn(), onError);
    await vi.waitUntil(() => onError.mock.calls.length > 0);
    expect(onError).toHaveBeenCalledWith(expect.stringMatching(/zakończone/));
    stop();
    vi.useRealTimers();
  });

  it("retries then polls job after repeated stream failures", async () => {
    vi.useFakeTimers();
    const onReconnecting = vi.fn();
    const onStatus = vi.fn();
    let eventsCalls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo) => {
        const url = typeof input === "string" ? input : input.url;
        if (url.includes("/events")) {
          eventsCalls += 1;
          return Promise.reject(new Error("network down"));
        }
        if (url.includes("/v1/jobs/job-1") && !url.includes("/events")) {
          return Promise.resolve(new Response(JSON.stringify(completedStatus)));
        }
        return Promise.reject(new Error(`unexpected ${url}`));
      }),
    );
    const stop = watchJobEvents("job-1", onStatus, vi.fn(), onReconnecting);
    await vi.runAllTimersAsync();
    await vi.waitUntil(() => onStatus.mock.calls.length > 0);
    expect(eventsCalls).toBe(MAX_SSE_RECONNECT_ATTEMPTS);
    expect(onReconnecting).toHaveBeenCalled();
    expect(onStatus).toHaveBeenCalledWith(
      expect.objectContaining({ status: "completed" }),
    );
    stop();
    vi.useRealTimers();
  });

  it("aborts in-flight stream on stop", async () => {
    const onStatus = vi.fn();
    const abortSignals: AbortSignal[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((_input, init?: RequestInit) => {
        if (init?.signal) abortSignals.push(init.signal);
        return new Promise<Response>(() => {});
      }),
    );
    const stop = watchJobEvents("job-1", onStatus, vi.fn());
    await Promise.resolve();
    expect(abortSignals.length).toBeGreaterThan(0);
    stop();
    expect(abortSignals[0]?.aborted).toBe(true);
  });
});

describe("conversations API", () => {
  it("POST and GET /v1/conversations", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.url;
        if (url === "/v1/conversations" && init?.method === "POST") {
          return Promise.resolve(
            new Response(JSON.stringify({ conversation_id: "c1" }), {
              status: 201,
            }),
          );
        }
        if (url === "/v1/conversations") {
          return Promise.resolve(
            new Response(JSON.stringify({ items: [] }), { status: 200 }),
          );
        }
        return Promise.reject(new Error(url));
      }),
    );
    const created = await createConversation();
    expect(created.conversation_id).toBe("c1");
    await listConversations();
  });

  it("GET conversation detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              conversation: {
                conversation_id: "c1",
                title: "T",
                created_at: "t",
                updated_at: "t",
                turns: 0,
              },
              items: [],
            }),
            { status: 200 },
          ),
        ),
      ),
    );
    const detail = await getConversation("c1");
    expect(detail.conversation.title).toBe("T");
  });
});

describe("getDocumentIngest", () => {
  it("GET /v1/documents/{id}/ingest", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo) => {
        const url = typeof input === "string" ? input : input.url;
        expect(url).toBe("/v1/documents/doc-x/ingest");
        return Promise.resolve(
          new Response(
            JSON.stringify({
              doc_id: "doc-x",
              job_id: "j1",
              status: "completed",
              trace: { steps: [] },
            }),
            { status: 200 },
          ),
        );
      }),
    );
    const data = await getDocumentIngest("doc-x");
    expect(data.status).toBe("completed");
  });
});

describe("getDocumentChunks", () => {
  it("returns 409 document_not_ready", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              error: "document_not_ready",
              detail: "not ready",
            }),
            { status: 409 },
          ),
        ),
      ),
    );
    await expect(getDocumentChunks("doc-1")).rejects.toMatchObject({
      status: 409,
    });
  });
});

describe("searchDocuments", () => {
  it("calls /v1/search?debug=true when debug option set", async () => {
    const sse = [
      "event: result",
      'data: {"trace_id":"tr_dbg","query_class":"retrieve","abstain":false,"degraded":[],"results":[],"timings_ms":{}}',
      "",
      "",
    ].join("\n");
    let requestUrl = "";
    const fetchMock = vi.fn((input: RequestInfo) => {
      requestUrl = typeof input === "string" ? input : input.url;
      return Promise.resolve(
        new Response(sse, {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    await searchDocuments({ query: "q" }, { debug: true });
    expect(fetchMock).toHaveBeenCalled();
    expect(requestUrl).toContain("/v1/search?debug=true");
  });

  it("does not send removed include_stages field", async () => {
    const sse = [
      "event: result",
      'data: {"trace_id":"tr_b","query_class":"retrieve","abstain":false,"degraded":[],"results":[],"timings_ms":{}}',
      "",
      "",
    ].join("\n");
    let requestBody: Record<string, unknown> = {};
    vi.stubGlobal(
      "fetch",
      vi.fn((_input: RequestInfo, init?: RequestInit) => {
        requestBody = JSON.parse(String(init?.body)) as Record<string, unknown>;
        return Promise.resolve(
          new Response(sse, {
            status: 200,
            headers: { "Content-Type": "text/event-stream" },
          }),
        );
      }),
    );
    await searchDocuments({ query: "ile kosztuje" });
    expect(requestBody).toEqual({ query: "ile kosztuje", top_k: 5 });
    expect(requestBody).not.toHaveProperty("include_stages");
  });

  it("throws on stream error frame with trace_id", async () => {
    const sse = [
      "event: error",
      'data: {"error":"router_failed","detail":"oops","trace_id":"tr_err"}',
      "",
      "",
    ].join("\n");
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(sse, {
            status: 200,
            headers: { "Content-Type": "text/event-stream" },
          }),
        ),
      ),
    );
    await expect(searchDocuments({ query: "q" })).rejects.toMatchObject({
      message: expect.stringMatching(/trace_id: tr_err/),
    });
  });

  it("detects mock from X-Mock header", async () => {
    const sse = [
      "event: result",
      'data: {"trace_id":"tr_a","query_class":"retrieve","abstain":false,"degraded":[],"results":[],"timings_ms":{}}',
      "",
      "",
    ].join("\n");
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(sse, {
            status: 200,
            headers: {
              "Content-Type": "text/event-stream",
              "X-Mock": "1",
            },
          }),
        ),
      ),
    );
    const data = await searchDocuments({ query: "q" });
    expect(data.mock).toBe(true);
  });

  it("ends without result frame", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response("event: stage\ndata: {}\n\n", {
            status: 200,
            headers: { "Content-Type": "text/event-stream" },
          }),
        ),
      ),
    );
    await expect(searchDocuments({ query: "q" })).rejects.toThrow(/bez wyniku/);
  });
});

describe("answerQuestion", () => {
  it("parses fragments, answer, and done frames", async () => {
    const fragments = {
      trace_id: "tr_x",
      query_class: "retrieve",
      abstain: true,
      degraded: [],
      results: [],
      timings_ms: {},
    };
    const sse = [
      "event: fragments",
      `data: ${JSON.stringify(fragments)}`,
      "",
      "event: answer",
      'data: {"text":"Nie wiem.","abstain":true,"stub":true}',
      "",
      "event: done",
      'data: {"trace_id":"tr_x"}',
      "",
      "",
    ].join("\n");
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(sse, {
            status: 200,
            headers: {
              "Content-Type": "text/event-stream",
              "X-Trace-Id": "tr_x",
            },
          }),
        ),
      ),
    );
    const data = await answerQuestion({ query: "pytanie" });
    expect(data.trace_id).toBe("tr_x");
    expect(data.answer).toEqual({
      text: "Nie wiem.",
      abstain: true,
      stub: true,
    });
    expect(data.fragments.results).toEqual([]);
  });

  it("maps index_unavailable to readable message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              error: "index_unavailable",
              trace_id: "tr_503",
            }),
            {
              status: 503,
              headers: { "Content-Type": "application/json" },
            },
          ),
        ),
      ),
    );
    await expect(answerQuestion({ query: "q" })).rejects.toMatchObject({
      message: expect.stringMatching(/retrievalu/),
      status: 503,
    });
  });

  it("invokes handlers in stream order and supports token frames", async () => {
    const fragments = {
      trace_id: "tr_stream",
      query_class: "retrieve",
      abstain: false,
      degraded: [],
      results: [],
      timings_ms: {},
    };
    const sse = [
      "event: fragments",
      `data: ${JSON.stringify(fragments)}`,
      "",
      "event: token",
      'data: {"delta":"Hej"}',
      "",
      "event: token",
      'data: {"delta":"!"}',
      "",
      "event: answer",
      'data: {"text":"Hej!","abstain":false}',
      "",
      "event: done",
      'data: {"trace_id":"tr_stream"}',
      "",
      "",
    ].join("\n");
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(sse, {
            status: 200,
            headers: { "Content-Type": "text/event-stream" },
          }),
        ),
      ),
    );
    const tokens: string[] = [];
    const phases: string[] = [];
    const data = await streamAnswerQuestion(
      { query: "q" },
      {
        onFragments: () => phases.push("fragments"),
        onToken: (delta) => tokens.push(delta),
        onAnswer: () => phases.push("answer"),
        onDone: () => phases.push("done"),
      },
    );
    expect(phases).toEqual(["fragments", "answer", "done"]);
    expect(tokens).toEqual(["Hej", "!"]);
    expect(data.answer.text).toBe("Hej!");
  });
});
