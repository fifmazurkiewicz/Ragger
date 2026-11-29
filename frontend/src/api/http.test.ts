import { afterEach, expect, it, vi } from "vitest";
import { fetchJson, HttpError } from "./http";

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
