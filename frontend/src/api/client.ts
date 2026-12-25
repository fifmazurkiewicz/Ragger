import { fetchJson, httpFetch, HttpError, parseApiError } from "./http";
import {
  MAX_SSE_RECONNECT_ATTEMPTS,
  readSseFrames,
  sleep,
  sseReconnectDelayMs,
} from "./sse";
import type {
  AnswerPayload,
  AnswerStreamResult,
  ApiError,
  AnswerRequest,
  ConversationDetail,
  ConversationListResponse,
  CreatedConversationResponse,
  ChunkContent,
  DocumentChunksResponse,
  DocumentIngestResponse,
  DocumentDetailResponse,
  DocumentListResponse,
  DocumentUploadResponse,
  ReplaceVersionResponse,
  IngestJobStatus,
  RestoreDocumentResponse,
  TrashDocumentResponse,
  SearchRequest,
  SearchResponse,
  StageEvent,
} from "./types";

export { HttpError } from "./http";

async function parseJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    await throwResponseError(response);
  }
  return response.json() as Promise<T>;
}

async function throwResponseError(response: Response): Promise<never> {
  const body = await parseApiError(response);
  throw new HttpError(
    response.status === 401
      ? describeSearchHttpError(response.status, body)
      : (body?.detail ?? body?.error ?? `HTTP ${response.status}`),
    response.status,
    body ?? undefined,
  );
}

export function describeAnswerHttpError(
  status: number,
  body?: ApiError | null,
): string {
  const trace = body?.trace_id ? ` (trace_id: ${body.trace_id})` : "";
  const detail = body?.detail ?? body?.error;
  switch (status) {
    case 404:
      if (body?.error === "conversation_not_found") {
        return `Rozmowa nie istnieje lub nie należy do tego kontekstu.${trace}`;
      }
      return `Odpowiedź niedostępna — endpoint API-02 nie jest jeszcze wdrożony.${trace}`;
    case 405:
      return `Odpowiedź niedostępna — endpoint API-02 nie jest jeszcze wdrożony.${trace}`;
    case 503:
      if (body?.error === "index_unavailable") {
        return `Indeks wyszukiwania niedostępny — odpowiedź wymaga retrievalu.${trace}`;
      }
      return detail ?? `Odpowiedź tymczasowo niedostępna (503).${trace}`;
    default:
      return describeSearchHttpError(status, body);
  }
}

export function describeSearchHttpError(
  status: number,
  body?: ApiError | null,
): string {
  const trace = body?.trace_id ? ` (trace_id: ${body.trace_id})` : "";
  const detail = body?.detail ?? body?.error;
  switch (status) {
    case 401:
      if (body?.error === "invalid_session") {
        return `Sesja wygasła — zaloguj się ponownie.${trace}`;
      }
      return `Brak dostępu do API (klucz nieprawidłowy).${trace}`;
    case 404:
    case 405:
      return `Wyszukiwanie niedostępne — endpoint API-11 nie jest jeszcze wdrożony.${trace}`;
    case 403:
      return `Brak dostępu do wyszukiwania${detail ? `: ${detail}` : ""}${trace}`;
    case 406:
      return `Nieobsługiwany format odpowiedzi${detail ? `: ${detail}` : ""}${trace}`;
    case 429:
      return `Zbyt wiele zapytań — spróbuj za chwilę.${trace}`;
    case 503:
      if (body?.error === "index_unavailable") {
        return `Indeks wyszukiwania niedostępny — spróbuj później.${trace}`;
      }
      return detail ?? `Wyszukiwanie tymczasowo niedostępne (503).${trace}`;
    default:
      return detail ?? `HTTP ${status}${trace}`;
  }
}

function parseJsonFrame<T>(data: string, context: string): T {
  try {
    return JSON.parse(data) as T;
  } catch {
    throw new Error(`Nieprawidłowa ramka strumienia (${context}).`);
  }
}

function formatStreamApiError(err: ApiError, httpStatus: number): HttpError {
  const parts = [err.detail ?? err.error];
  if (err.trace_id) parts.push(`trace_id: ${err.trace_id}`);
  return new HttpError(parts.filter(Boolean).join(" · "), httpStatus, err);
}

export async function fetchHealth(
  signal?: AbortSignal,
): Promise<{ status: string }> {
  return fetchJson<{ status: string }>("/health", { signal });
}

const QDRANT_READYZ_PATH = "/qdrant/readyz";

export async function fetchQdrantReady(
  signal?: AbortSignal,
): Promise<{ status: "ok" | "down" }> {
  if (import.meta.env.MODE === "test") {
    return { status: "ok" };
  }
  try {
    const response = await httpFetch(QDRANT_READYZ_PATH, { signal });
    return { status: response.ok ? "ok" : "down" };
  } catch {
    return { status: "down" };
  }
}

export type UploadDocumentsOptions = {
  signal?: AbortSignal;
  /** API-03 (R5): backend zwróci ten sam wynik przy powtórzeniu; R0 ignoruje nagłówek. */
  idempotencyKey?: string;
  /** R5: JSON w polu multipart `target` (`docs/ingest-api.md`); R0 może ignorować. */
  target?: string;
};

export type UploadDocumentsResult = DocumentUploadResponse & {
  idempotencyReplayed: boolean;
};

export async function uploadDocuments(
  files: File[],
  options?: UploadDocumentsOptions,
): Promise<UploadDocumentsResult> {
  const form = new FormData();
  for (const file of files) {
    form.append("files[]", file);
  }
  const target = options?.target?.trim();
  if (target) {
    form.append("target", target);
  }
  const headers: HeadersInit = {};
  const key = options?.idempotencyKey?.trim();
  if (key) {
    headers["Idempotency-Key"] = key;
  }
  const response = await httpFetch("/v1/documents", {
    method: "POST",
    body: form,
    signal: options?.signal,
    headers: Object.keys(headers).length ? headers : undefined,
  });
  const payload = await parseJson<DocumentUploadResponse>(response);
  return {
    ...payload,
    idempotencyReplayed:
      response.headers.get("Idempotency-Replayed") === "true",
  };
}

export async function replaceDocumentVersion(
  docId: string,
  file: File,
  signal?: AbortSignal,
): Promise<ReplaceVersionResponse> {
  const form = new FormData();
  form.append("file", file);
  const response = await httpFetch(
    `/v1/documents/${encodeURIComponent(docId)}`,
    { method: "PUT", body: form, signal },
  );
  return parseJson<ReplaceVersionResponse>(response);
}

export async function getDocument(
  docId: string,
  signal?: AbortSignal,
): Promise<DocumentDetailResponse> {
  return fetchJson<DocumentDetailResponse>(
    `/v1/documents/${encodeURIComponent(docId)}`,
    { signal },
  );
}

export async function listDocuments(options?: {
  includeDeleted?: boolean;
  /** `my` | `group` — `docs/ingest-api.md`; pominięcie = oba widoki */
  target?: "my" | "group";
  signal?: AbortSignal;
}): Promise<DocumentListResponse> {
  const params = new URLSearchParams();
  if (options?.includeDeleted) {
    params.set("include_deleted", "true");
  }
  const target = options?.target?.trim();
  if (target) {
    params.set("target", target);
  }
  const qs = params.toString();
  const path = qs ? `/v1/documents?${qs}` : "/v1/documents";
  return fetchJson<DocumentListResponse>(path, { signal: options?.signal });
}

export async function trashDocument(
  docId: string,
  signal?: AbortSignal,
): Promise<TrashDocumentResponse> {
  const response = await httpFetch(
    `/v1/documents/${encodeURIComponent(docId)}`,
    { method: "DELETE", signal },
  );
  return parseJson(response);
}

/** ING-10: trwałe usunięcie dokumentu z kosza (`DELETE ?purge=true` → 204). */
export async function purgeDocument(
  docId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await httpFetch(
    `/v1/documents/${encodeURIComponent(docId)}?purge=true`,
    { method: "DELETE", signal },
  );
  if (response.status === 204) return;
  if (!response.ok) {
    const body = await parseApiError(response);
    throw new HttpError(
      body?.detail ?? body?.error ?? `HTTP ${response.status}`,
      response.status,
      body ?? undefined,
    );
  }
  await response.text();
}

export async function restoreDocument(
  docId: string,
  signal?: AbortSignal,
): Promise<RestoreDocumentResponse> {
  const response = await httpFetch(
    `/v1/documents/${encodeURIComponent(docId)}/restore`,
    { method: "POST", signal },
  );
  return parseJson(response);
}

export async function getIngestJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<IngestJobStatus> {
  return fetchJson<IngestJobStatus>(`/v1/jobs/${encodeURIComponent(jobId)}`, {
    signal,
  });
}

/** ING-11: anuluj job w kolejce lub w toku (`POST /v1/jobs/{id}/cancel`). */
export async function cancelIngestJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<IngestJobStatus> {
  return fetchJson<IngestJobStatus>(
    `/v1/jobs/${encodeURIComponent(jobId)}/cancel`,
    { method: "POST", signal },
  );
}

export { MAX_SSE_CONNECTING_ATTEMPTS, MAX_SSE_RECONNECT_ATTEMPTS } from "./sse";

const TERMINAL_INGEST = new Set<IngestJobStatus["status"]>([
  "completed",
  "failed",
]);

const POLL_INTERVAL_START_MS = 1500;
const POLL_INTERVAL_MAX_MS = 5000;

function jobEventsUrl(jobId: string): string {
  return `/v1/jobs/${encodeURIComponent(jobId)}/events`;
}

async function pollJobUntilTerminal(
  jobId: string,
  onStatus: (status: IngestJobStatus) => void,
  onError: (message: string) => void,
  onReconnecting: (() => void) | undefined,
  signal: AbortSignal,
): Promise<void> {
  let interval = POLL_INTERVAL_START_MS;
  while (!signal.aborted) {
    onReconnecting?.();
    try {
      const status = await getIngestJob(jobId, signal);
      onStatus(status);
      if (TERMINAL_INGEST.has(status.status)) return;
    } catch (error) {
      if (signal.aborted) return;
      const message =
        error instanceof HttpError
          ? (error.body?.detail ?? error.message)
          : error instanceof Error
            ? error.message
            : "Polling statusu ingestu nie powiódł się.";
      onError(message);
      return;
    }
    await sleep(interval, signal);
    interval = Math.min(interval * 2, POLL_INTERVAL_MAX_MS);
  }
}

async function consumeIngestSse(
  response: Response,
  onStatus: (status: IngestJobStatus) => void,
  onError: (message: string) => void,
): Promise<"terminal" | "eof" | "error"> {
  if (!response.body) {
    onError("Brak strumienia SSE ingestu.");
    return "error";
  }
  for await (const frame of readSseFrames(response.body)) {
    if (frame.event === "status") {
      try {
        const status = parseJsonFrame<IngestJobStatus>(frame.data, "status");
        onStatus(status);
        if (TERMINAL_INGEST.has(status.status)) return "terminal";
      } catch {
        onError("Nieprawidłowa ramka statusu ingestu.");
        return "error";
      }
    } else if (frame.event === "error") {
      try {
        const body = parseJsonFrame<ApiError>(frame.data, "error");
        onError(body.detail ?? body.error ?? "Błąd strumienia ingestu.");
      } catch (error) {
        onError(
          error instanceof Error ? error.message : "Błąd strumienia ingestu.",
        );
      }
      return "error";
    }
  }
  return "eof";
}

export function watchJobEvents(
  jobId: string,
  onStatus: (status: IngestJobStatus) => void,
  onError: (message: string) => void,
  onReconnecting?: () => void,
): () => void {
  const controller = new AbortController();
  let reconnectAttempts = 0;

  const stop = () => {
    controller.abort();
  };

  const run = async () => {
    const { signal } = controller;
    while (!signal.aborted) {
      try {
        const response = await httpFetch(jobEventsUrl(jobId), {
          headers: { Accept: "text/event-stream" },
          signal,
        });
        if (!response.ok) {
          const body = await parseApiError(response);
          throw new HttpError(
            body?.detail ?? body?.error ?? `HTTP ${response.status}`,
            response.status,
            body ?? undefined,
          );
        }
        reconnectAttempts = 0;
        const outcome = await consumeIngestSse(response, onStatus, onError);
        if (outcome === "terminal" || outcome === "error") return;
        if (signal.aborted) return;
      } catch (error) {
        if (signal.aborted) return;
        if (error instanceof HttpError && error.status === 404) {
          onError(
            `Połączenie SSE zakończone (job ${jobId}). Dokument mógł zostać usunięty lub wygasnąć.`,
          );
          return;
        }
        reconnectAttempts += 1;
        if (reconnectAttempts >= MAX_SSE_RECONNECT_ATTEMPTS) {
          try {
            await pollJobUntilTerminal(
              jobId,
              onStatus,
              onError,
              onReconnecting,
              signal,
            );
          } catch {
            /* abort */
          }
          return;
        }
        onReconnecting?.();
        try {
          await sleep(sseReconnectDelayMs(reconnectAttempts), signal);
        } catch {
          return;
        }
      }
    }
  };

  void run();
  return stop;
}

export async function createConversation(
  signal?: AbortSignal,
): Promise<CreatedConversationResponse> {
  const response = await httpFetch("/v1/conversations", {
    method: "POST",
    signal,
  });
  return parseJson(response);
}

export async function listConversations(
  signal?: AbortSignal,
): Promise<ConversationListResponse> {
  const response = await httpFetch("/v1/conversations", { signal });
  return parseJson(response);
}

export async function getConversation(
  conversationId: string,
  signal?: AbortSignal,
): Promise<ConversationDetail> {
  const response = await httpFetch(
    `/v1/conversations/${encodeURIComponent(conversationId)}`,
    { signal },
  );
  return parseJson(response);
}

export async function deleteConversation(
  conversationId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await httpFetch(
    `/v1/conversations/${encodeURIComponent(conversationId)}`,
    { method: "DELETE", signal },
  );
  if (!response.ok && response.status !== 204) {
    await throwResponseError(response);
  }
}

export async function getDocumentIngest(
  docId: string,
  signal?: AbortSignal,
): Promise<DocumentIngestResponse> {
  const response = await httpFetch(
    `/v1/documents/${encodeURIComponent(docId)}/ingest`,
    { signal },
  );
  return parseJson(response);
}

export async function getDocumentChunks(
  docId: string,
  offset = 0,
  limit = 100,
  signal?: AbortSignal,
): Promise<DocumentChunksResponse> {
  const params = new URLSearchParams({
    offset: String(offset),
    limit: String(limit),
  });
  const response = await httpFetch(
    `/v1/documents/${encodeURIComponent(docId)}/chunks?${params}`,
    { signal },
  );
  return parseJson(response);
}

/** D-122: leniwa treść chunka dla UI diagnostycznego (ACL jak /v1/search). */
export async function getChunkContent(
  chunkId: string,
  signal?: AbortSignal,
): Promise<ChunkContent> {
  const response = await httpFetch(
    `/v1/chunks/${encodeURIComponent(chunkId)}`,
    { signal },
  );
  return parseJson(response);
}

export type SearchStreamResult = SearchResponse & {
  stage_events: StageEvent[];
  mock: boolean;
};

export type SearchDocumentsOptions = {
  signal?: AbortSignal;
  /** IDX-07: lista kandydatów per etap w polu `trace` odpowiedzi. */
  debug?: boolean;
  /** `/v1/simplybot/search` = dokładnie wyszukiwanie SimplyBota (D-145). */
  endpoint?: SearchEndpoint;
};

export type SearchEndpoint = "/v1/search" | "/v1/simplybot/search";

export async function searchDocuments(
  body: SearchRequest,
  options?: SearchDocumentsOptions,
): Promise<SearchStreamResult> {
  const debug = options?.debug === true;
  const endpoint = options?.endpoint ?? "/v1/search";
  const path = debug ? `${endpoint}?debug=true` : endpoint;
  const response = await httpFetch(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({
      top_k: 5,
      ...body,
    }),
    signal: options?.signal,
  });

  const contentType = response.headers.get("content-type") ?? "";
  const mockHeader = response.headers.get("X-Mock") === "1";

  if (!response.ok) {
    const errBody = await parseApiError(response);
    throw new HttpError(
      describeSearchHttpError(response.status, errBody),
      response.status,
      errBody ?? undefined,
    );
  }

  if (contentType.includes("text/event-stream") && response.body) {
    const stage_events: StageEvent[] = [];
    let result: SearchResponse | null = null;
    for await (const frame of readSseFrames(response.body)) {
      if (frame.event === "stage") {
        stage_events.push(parseJsonFrame<StageEvent>(frame.data, "stage"));
      } else if (frame.event === "result") {
        result = parseJsonFrame<SearchResponse>(frame.data, "result");
      } else if (frame.event === "error") {
        const err = parseJsonFrame<ApiError>(frame.data, "error");
        throw formatStreamApiError(err, response.status);
      }
    }
    if (!result) {
      throw new Error("Strumień wyszukiwania zakończony bez wyniku.");
    }
    const mock = mockHeader || result.trace_id.startsWith("mock_");
    return { ...result, stage_events, mock };
  }

  const json = (await response.json()) as SearchResponse;
  const mock = mockHeader || json.trace_id.startsWith("mock_");
  return { ...json, stage_events: [], mock };
}

export type AnswerSseHandlers = {
  onFragments?: (payload: SearchResponse) => void;
  onAnswer?: (payload: AnswerPayload) => void;
  onToken?: (delta: string) => void;
  onDone?: (traceId: string) => void;
};

export async function streamAnswerQuestion(
  body: AnswerRequest,
  handlers: AnswerSseHandlers = {},
  signal?: AbortSignal,
  options?: { debug?: boolean },
): Promise<AnswerStreamResult> {
  const path = options?.debug ? "/v1/answer?debug=true" : "/v1/answer";
  const response = await httpFetch(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({
      top_k: 5,
      ...body,
    }),
    signal,
  });

  const contentType = response.headers.get("content-type") ?? "";

  if (!response.ok) {
    const errBody = await parseApiError(response);
    throw new HttpError(
      describeAnswerHttpError(response.status, errBody),
      response.status,
      errBody ?? undefined,
    );
  }

  if (!contentType.includes("text/event-stream") || !response.body) {
    throw new Error("Odpowiedź wymaga strumienia SSE.");
  }

  let fragments: SearchResponse | null = null;
  let answer: AnswerPayload | null = null;
  let doneTraceId: string | null = null;

  for await (const frame of readSseFrames(response.body)) {
    if (frame.event === "fragments") {
      fragments = parseJsonFrame<SearchResponse>(frame.data, "fragments");
      handlers.onFragments?.(fragments);
    } else if (frame.event === "answer") {
      answer = parseJsonFrame<AnswerPayload>(frame.data, "answer");
      handlers.onAnswer?.(answer);
    } else if (frame.event === "token") {
      const token = parseJsonFrame<{ delta?: string; text?: string }>(
        frame.data,
        "token",
      );
      const delta = token.delta ?? token.text ?? "";
      if (delta) handlers.onToken?.(delta);
    } else if (frame.event === "done") {
      const done = parseJsonFrame<{ trace_id: string }>(frame.data, "done");
      doneTraceId = done.trace_id;
      handlers.onDone?.(done.trace_id);
    } else if (frame.event === "error") {
      const err = parseJsonFrame<ApiError>(frame.data, "error");
      throw formatStreamApiError(err, response.status);
    }
  }

  const headerTrace = response.headers.get("X-Trace-Id");
  const trace_id = doneTraceId ?? headerTrace ?? fragments?.trace_id ?? "";
  if (!fragments || !answer || !trace_id) {
    throw new Error("Strumień odpowiedzi zakończony bez pełnego wyniku.");
  }

  return { trace_id, fragments, answer };
}

export async function answerQuestion(
  body: AnswerRequest,
  signal?: AbortSignal,
): Promise<AnswerStreamResult> {
  return streamAnswerQuestion(body, {}, signal);
}
