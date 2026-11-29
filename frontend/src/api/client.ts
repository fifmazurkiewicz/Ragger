import type {
  DocumentChunksResponse,
  DocumentUploadResponse,
  IngestJobStatus,
  SearchRequest,
  SearchResponse,
} from "./types";

async function parseJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `HTTP ${response.status}`);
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
  form.append("target", JSON.stringify({ kind: "private" }));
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

export async function getDocumentChunks(
  docId: string,
): Promise<DocumentChunksResponse> {
  const response = await fetch(
    `/v1/documents/${encodeURIComponent(docId)}/chunks`,
  );
  return parseJson(response);
}

export async function searchDocuments(
  body: SearchRequest,
): Promise<SearchResponse> {
  const response = await fetch("/v1/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      top_k: 5,
      include_stages: true,
      ...body,
    }),
  });
  return parseJson(response);
}
