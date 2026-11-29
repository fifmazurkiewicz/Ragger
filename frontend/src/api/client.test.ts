import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  describeSearchHttpError,
  getDocumentChunks,
  HttpError,
  MAX_SSE_CONNECTING_ATTEMPTS,
  searchDocuments,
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

type Listener = (ev: Event) => void;

class MockEventSource {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSED = 2;
  readyState = MockEventSource.OPEN;
  url: string;
  private listeners = new Map<string, Listener[]>();
  close = vi.fn(() => {
    this.readyState = MockEventSource.CLOSED;
  });

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }

  static instances: MockEventSource[] = [];

  addEventListener(type: string, fn: Listener) {
    const list = this.listeners.get(type) ?? [];
    list.push(fn);
    this.listeners.set(type, list);
  }

  removeEventListener(type: string, fn: Listener) {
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
  vi.stubGlobal("EventSource", MockEventSource);
});

describe("watchJobEvents", () => {
  it("closes after terminal completed status", () => {
    const onStatus = vi.fn();
    watchJobEvents("job-1", onStatus, vi.fn());
    const source = MockEventSource.instances[0]!;
    source.emit(
      "status",
      new MessageEvent("status", {
        data: JSON.stringify({
          job_id: "job-1",
          batch_id: "b",
          doc_id: "d",
          status: "completed",
          chunks_count: 3,
          error_code: null,
          created_at: "",
          updated_at: "",
        }),
      }),
    );
    expect(onStatus).toHaveBeenCalled();
    expect(source.close).not.toHaveBeenCalled();
  });

  it("closes source on contract error event", () => {
    const onError = vi.fn();
    watchJobEvents("job-1", vi.fn(), onError);
    const source = MockEventSource.instances[0]!;
    source.emit(
      "error",
      new MessageEvent("error", {
        data: JSON.stringify({ error: "parse_failed", detail: "fail" }),
      }),
    );
    expect(onError).toHaveBeenCalledWith("fail");
    expect(source.close).toHaveBeenCalled();
  });

  it("reports CLOSED connection without MessageEvent", () => {
    const onError = vi.fn();
    watchJobEvents("job-1", vi.fn(), onError);
    const source = MockEventSource.instances[0]!;
    source.readyState = MockEventSource.CLOSED;
    source.emit("error", new Event("error"));
    expect(onError).toHaveBeenCalledWith(expect.stringMatching(/zakończone/));
    expect(source.close).toHaveBeenCalled();
  });

  it("notifies on reconnecting", () => {
    const onReconnecting = vi.fn();
    watchJobEvents("job-1", vi.fn(), vi.fn(), onReconnecting);
    const source = MockEventSource.instances[0]!;
    source.readyState = MockEventSource.CONNECTING;
    source.emit("error", new Event("error"));
    expect(onReconnecting).toHaveBeenCalled();
  });

  it("gives up after repeated CONNECTING without recovery", () => {
    const onReconnecting = vi.fn();
    const onError = vi.fn();
    watchJobEvents("job-1", vi.fn(), onError, onReconnecting);
    const source = MockEventSource.instances[0]!;
    source.readyState = MockEventSource.CONNECTING;
    for (let i = 0; i < MAX_SSE_CONNECTING_ATTEMPTS - 1; i += 1) {
      source.emit("error", new Event("error"));
    }
    expect(onReconnecting).toHaveBeenCalledTimes(
      MAX_SSE_CONNECTING_ATTEMPTS - 1,
    );
    expect(onError).not.toHaveBeenCalled();
    source.emit("error", new Event("error"));
    expect(onError).toHaveBeenCalledWith(expect.stringMatching(/próbach/));
    expect(source.close).toHaveBeenCalled();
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
