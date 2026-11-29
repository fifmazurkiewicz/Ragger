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

async function parseApiError(response: Response): Promise<ApiError | null> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as ApiError;
  } catch {
    return { error: `http_${response.status}`, detail: text };
  }
}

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

export async function fetchHealth(): Promise<{ status: string }> {
  const response = await fetch("/health");
  return parseJson(response);
}

export async function uploadDocuments(
  files: File[],
): Promise<DocumentUploadResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append("files[]", file);
  }
  const response = await fetch("/v1/documents", {
    method: "POST",
    body: form,
  });
  return parseJson(response);
}

export async function getIngestJob(jobId: string): Promise<IngestJobStatus> {
  const response = await fetch(`/v1/jobs/${encodeURIComponent(jobId)}`);
  return parseJson(response);
}

export function watchJobEvents(
  jobId: string,
  onStatus: (status: IngestJobStatus) => void,
  onError: (message: string) => void,
): () => void {
  const url = `/v1/jobs/${encodeURIComponent(jobId)}/events`;
  const source = new EventSource(url);

  const onStatusEvent = (ev: Event) => {
    const msg = ev as MessageEvent<string>;
    try {
      onStatus(JSON.parse(msg.data) as IngestJobStatus);
    } catch {
      onError("Nieprawidłowa ramka statusu ingestu.");
    }
  };

  const onStreamErrorEvent = (ev: Event) => {
    if (!(ev instanceof MessageEvent)) return;
    try {
      const body = JSON.parse(String(ev.data)) as ApiError;
      onError(body.detail ?? body.error);
    } catch {
      onError("Błąd strumienia ingestu.");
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
): Promise<DocumentChunksResponse> {
  const params = new URLSearchParams({
    offset: String(offset),
    limit: String(limit),
  });
  const response = await fetch(
    `/v1/documents/${encodeURIComponent(docId)}/chunks?${params}`,
  );
  return parseJson(response);
}

export type SearchStreamResult = SearchResponse & {
  stage_events: StageEvent[];
};

export async function searchDocuments(
  body: SearchRequest,
  signal?: AbortSignal,
): Promise<SearchStreamResult> {
  const response = await fetch("/v1/search", {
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

  if (!response.ok) {
    const errBody = await parseApiError(response);
    throw new HttpError(
      errBody?.detail ?? errBody?.error ?? `HTTP ${response.status}`,
      response.status,
      errBody ?? undefined,
    );
  }

  if (contentType.includes("text/event-stream") && response.body) {
    const stage_events: StageEvent[] = [];
    let result: SearchResponse | null = null;
    for await (const frame of readSseFrames(response.body)) {
      if (frame.event === "stage") {
        stage_events.push(JSON.parse(frame.data) as StageEvent);
      } else if (frame.event === "result") {
        result = JSON.parse(frame.data) as SearchResponse;
      } else if (frame.event === "error") {
        const err = JSON.parse(frame.data) as ApiError;
        throw new HttpError(err.detail ?? err.error, response.status, err);
      }
    }
    if (!result) {
      throw new Error("Strumień wyszukiwania zakończony bez wyniku.");
    }
    return { ...result, stage_events };
  }

  const json = (await response.json()) as SearchResponse;
  return { ...json, stage_events: [] };
}
