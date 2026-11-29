import type { ApiError } from "./types";

export class HttpError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly body?: ApiError,
  ) {
    super(message);
    this.name = "HttpError";
  }
}

export async function parseApiError(
  response: Response,
): Promise<ApiError | null> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as ApiError;
  } catch {
    return { error: `http_${response.status}`, detail: text };
  }
}

export type HttpRequestInit = RequestInit & { signal?: AbortSignal };

/** Wspólny wrapper fetch — same-origin, opcjonalny AbortSignal. */
export async function httpFetch(
  input: string,
  init?: HttpRequestInit,
): Promise<Response> {
  return fetch(input, {
    credentials: "same-origin",
    ...init,
  });
}

export async function fetchJson<T>(
  input: string,
  init?: HttpRequestInit,
): Promise<T> {
  const response = await httpFetch(input, init);
  if (!response.ok) {
    const body = await parseApiError(response);
    throw new HttpError(
      body?.detail ?? body?.error ?? `HTTP ${response.status}`,
      response.status,
      body ?? undefined,
    );
  }
  return response.json() as Promise<T>;
}
