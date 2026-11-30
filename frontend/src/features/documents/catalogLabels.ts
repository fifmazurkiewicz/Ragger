import type { DocumentSummary, IngestJobStatus } from "../../api/types";
import { ingestStepLabel } from "../ingest/ingestLabels";

const dateFormatter = new Intl.DateTimeFormat("pl-PL", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function formatCatalogDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return dateFormatter.format(date);
}

export function catalogIngestLabel(status: string | null): string {
  if (!status) return "—";
  if (
    status === "queued" ||
    status === "parsing" ||
    status === "chunking" ||
    status === "indexing" ||
    status === "completed" ||
    status === "failed"
  ) {
    return ingestStepLabel(status as IngestJobStatus["status"]);
  }
  return status;
}

export function catalogRowKey(item: DocumentSummary): string {
  return item.document.doc_id;
}

/** `undefined` = jeszcze nie pobrano ze śladu ingestu. */
export function formatCatalogChunkCount(
  count: number | null | undefined,
): string {
  if (count === undefined) return "…";
  if (count === null) return "—";
  return String(count);
}
