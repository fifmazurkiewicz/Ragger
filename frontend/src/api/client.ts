import { fetchJson, httpFetch, HttpError, parseApiError } from "./http";
import { readSseFrames } from "./sse";
import type {
  ApiError,
  DocumentChunksResponse,
  DocumentUploadResponse,
  IngestJobStatus,
  SearchRequest,
  SearchResponse,
  StageEvent,
} from "./types";

export { HttpError } from "./http";

async function parseJson<T>(response: Response): Promise<T> {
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

export function describeSearchHttpError(
  status: number,
  body?: ApiError | null,
): string {
  const trace = body?.trace_id ? ` (trace_id: ${body.trace_id})` : "";
  const detail = body?.detail ?? body?.error;
  switch (status) {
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

export async function uploadDocuments(
  files: File[],
  signal?: AbortSignal,
): Promise<DocumentUploadResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append("files[]", file);
  }
  const response = await httpFetch("/v1/documents", {
    method: "POST",
    body: form,
    signal,
  });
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

/** Po tylu zdarzeniach CONNECTING bez odzyskania połączenia kończymy SSE z błędem. */
export const MAX_SSE_CONNECTING_ATTEMPTS = 12;

export function watchJobEvents(
  jobId: string,
  onStatus: (status: IngestJobStatus) => void,
  onError: (message: string) => void,
  onReconnecting?: () => void,
): () => void {
  const url = `/v1/jobs/${encodeURIComponent(jobId)}/events`;
  const source = new EventSource(url);
  let connectingAttempts = 0;

  const onStatusEvent = (ev: Event) => {
    connectingAttempts = 0;
    const msg = ev as MessageEvent<string>;
    try {
      onStatus(parseJsonFrame<IngestJobStatus>(msg.data, "status"));
    } catch {
      onError("Nieprawidłowa ramka statusu ingestu.");
      source.close();
    }
  };

  const onStreamErrorEvent = (ev: Event) => {
    if (ev instanceof MessageEvent) {
      try {
        const body = parseJsonFrame<ApiError>(String(ev.data), "error");
        onError(body.detail ?? body.error ?? "Błąd strumienia ingestu.");
      } catch (error) {
        onError(
          error instanceof Error ? error.message : "Błąd strumienia ingestu.",
        );
      }
      source.close();
      return;
    }
    if (source.readyState === EventSource.CLOSED) {
      onError(
        `Połączenie SSE zakończone (job ${jobId}). Dokument mógł zostać usunięty lub wygasnąć.`,
      );
      source.close();
      return;
    }
    if (source.readyState === EventSource.CONNECTING) {
      connectingAttempts += 1;
      if (connectingAttempts >= MAX_SSE_CONNECTING_ATTEMPTS) {
        onError(
          `Nie udało się przywrócić połączenia SSE (job ${jobId}) po ${MAX_SSE_CONNECTING_ATTEMPTS} próbach.`,
        );
        source.close();
        return;
      }
      onReconnecting?.();
    }
  };

  source.addEventListener("status", onStatusEvent);
  source.addEventListener("error", onStreamErrorEvent);

  return () => {
    source.removeEventListener("status", onStatusEvent);
    source.removeEventListener("error", onStreamErrorEvent);
    source.close();
  };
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

export type SearchStreamResult = SearchResponse & {
  stage_events: StageEvent[];
  mock: boolean;
};

export async function searchDocuments(
  body: SearchRequest,
  signal?: AbortSignal,
): Promise<SearchStreamResult> {
  const response = await httpFetch("/v1/search", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({
      top_k: 5,
      include_stages: true,
      ...body,
    }),
    signal,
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
