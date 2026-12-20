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

export const SESSION_EXPIRED_EVENT = "ragger:session-expired";
export const AUTH_SESSION_CHANGED_EVENT = "ragger:auth-session-changed";
const INVALID_SESSION_HEADER = "X-Ragger-Session-Invalid";

function notifySessionExpired(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  }
}

/** Wspólny wrapper fetch — same-origin, opcjonalny AbortSignal. */
export async function httpFetch(
  input: string,
  init?: HttpRequestInit,
): Promise<Response> {
  const request = {
    credentials: "same-origin",
    ...init,
  } satisfies HttpRequestInit;
  const response = await fetch(input, request);
  if (
    response.status !== 401 ||
    response.headers.get(INVALID_SESSION_HEADER) !== "1"
  ) {
    return response;
  }

  notifySessionExpired();
  const retried = await fetch(input, request);
  return retried.status === 401 ? response : retried;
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
