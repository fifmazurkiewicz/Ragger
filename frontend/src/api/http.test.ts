import { afterEach, expect, it, vi } from "vitest";
import { fetchJson, HttpError, SESSION_EXPIRED_EVENT } from "./http";

afterEach(() => {
  vi.unstubAllGlobals();
});

it("fetchJson throws HttpError with parsed body", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            error: "validation_error",
            detail: "Błąd",
            trace_id: "tr_h",
          }),
          { status: 422 },
        ),
      ),
    ),
  );
  await expect(fetchJson("/x")).rejects.toMatchObject({
    name: "HttpError",
    status: 422,
    body: { error: "validation_error", trace_id: "tr_h" },
  } satisfies Partial<HttpError>);
});

it("passes AbortSignal to fetch", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );
  vi.stubGlobal("fetch", fetchMock);
  const controller = new AbortController();
  await fetchJson("/ok", { signal: controller.signal });
  const init = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
  expect(init?.signal).toBe(controller.signal);
});

it("clears stale session state and retries a request exactly once", async () => {
  const expired = vi.fn();
  window.addEventListener(SESSION_EXPIRED_EVENT, expired);
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ error: "invalid_session", detail: "invalid_session" }),
        {
          status: 401,
          headers: { "X-Ragger-Session-Invalid": "1" },
        },
      ),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ items: [] }), { status: 200 }),
    );
  vi.stubGlobal("fetch", fetchMock);

  await expect(fetchJson("/v1/conversations")).resolves.toEqual({ items: [] });
  expect(fetchMock).toHaveBeenCalledTimes(2);
  expect(expired).toHaveBeenCalledTimes(1);
  window.removeEventListener(SESSION_EXPIRED_EVENT, expired);
});

it("does not loop when retry after a stale session is also unauthorized", async () => {
  const first = new Response(
    JSON.stringify({ error: "invalid_session", detail: "invalid_session" }),
    { status: 401, headers: { "X-Ragger-Session-Invalid": "1" } },
  );
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(first)
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ error: "invalid_api_key", detail: "invalid_api_key" }),
        { status: 401 },
      ),
    );
  vi.stubGlobal("fetch", fetchMock);

  await expect(fetchJson("/v1/conversations")).rejects.toMatchObject({
    status: 401,
    body: { error: "invalid_session" },
  });
  expect(fetchMock).toHaveBeenCalledTimes(2);
});
