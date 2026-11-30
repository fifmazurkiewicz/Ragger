import { getDocumentIngest } from "../../api/client";
import type { DocumentSummary } from "../../api/types";
import { ingestTraceChunkCount } from "./documentChunkAggregates";

/** UI-07: liczba chunków ze śladu ingestu (GET …/ingest), bez listy chunków. */
export async function prefetchCatalogChunkCounts(
  items: DocumentSummary[],
  onDoc: (docId: string, count: number | null) => void,
  signal?: AbortSignal,
): Promise<void> {
  const completed = items.filter(
    (row) =>
      row.ingest_status === "completed" && row.document.deleted_at == null,
  );
  for (const row of completed) {
    if (signal?.aborted) return;
    const docId = row.document.doc_id;
    try {
      const ingest = await getDocumentIngest(docId, signal);
      onDoc(docId, ingestTraceChunkCount(ingest));
    } catch {
      if (signal?.aborted) return;
      onDoc(docId, null);
    }
  }
}
