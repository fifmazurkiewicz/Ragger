import { getDocumentIngest } from "../../api/client";
import type { DocumentSummary } from "../../api/types";
import { ingestTraceChunkCount } from "./documentChunkAggregates";

/** Limit parallel ingest traces so catalog refresh does not burst the API. */
export const PREFETCH_INGEST_CONCURRENCY = 3;

async function prefetchOne(
  docId: string,
  onDoc: (docId: string, count: number | null) => void,
  signal?: AbortSignal,
): Promise<void> {
  try {
    const ingest = await getDocumentIngest(docId, signal);
    onDoc(docId, ingestTraceChunkCount(ingest));
  } catch {
    if (signal?.aborted) return;
    onDoc(docId, null);
  }
}

/** UI-07: liczba chunków ze śladu ingestu (GET …/ingest), bez listy chunków. */
export async function prefetchCatalogChunkCounts(
  items: DocumentSummary[],
  onDoc: (docId: string, count: number | null) => void,
  signal?: AbortSignal,
  concurrency: number = PREFETCH_INGEST_CONCURRENCY,
): Promise<void> {
  const completed = items.filter(
    (row) =>
      row.ingest_status === "completed" && row.document.deleted_at == null,
  );
  const limit = Math.max(1, Math.min(concurrency, completed.length || 1));
  let next = 0;

  async function worker(): Promise<void> {
    while (next < completed.length) {
      if (signal?.aborted) return;
      const row = completed[next++];
      await prefetchOne(row.document.doc_id, onDoc, signal);
    }
  }

  await Promise.all(Array.from({ length: limit }, () => worker()));
}
