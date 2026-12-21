import type { IngestJobStatus } from "../../api/types";

export const TERMINAL_JOB = new Set(["completed", "failed"]);

export function ingestProgress(status: IngestJobStatus["status"]): number {
  switch (status) {
    case "queued":
      return 10;
    case "parsing":
      return 30;
    case "chunking":
      return 55;
    case "indexing":
      return 80;
    case "completed":
      return 100;
    case "failed":
      return 100;
    default:
      return 0;
  }
}

export function ingestStepLabel(status: IngestJobStatus["status"]): string {
  switch (status) {
    case "queued":
      return "Kolejka";
    case "parsing":
      return "Docling";
    case "chunking":
      return "Chunkowanie";
    case "indexing":
      return "Indeksowanie";
    case "completed":
      return "Gotowe";
    case "failed":
      return "Błąd";
    default:
      return status;
  }
}

export function ingestErrorLabel(
  code: NonNullable<IngestJobStatus["error_code"]>,
): string {
  switch (code) {
    case "index_unavailable":
      return "Indeks niedostępny (503) — ingest przerwany.";
    case "embedding_unavailable":
      return "Embeddingi niedostępne — ingest przerwany.";
    case "invalid_pdf":
      return "Nieprawidłowy plik PDF.";
    case "invalid_docx":
      return "Nieprawidłowy plik DOCX (makra, szyfrowanie lub uszkodzone archiwum są odrzucane).";
    case "parse_failed":
      return "Parsowanie dokumentu nie powiodło się.";
    case "interrupted":
      return "Ingest przerwany.";
    case "cancelled":
      return "Ingest anulowany.";
    default:
      return `error_code: ${code}`;
  }
}

export function ingestQueueHint(status: IngestJobStatus): string | null {
  if (status.status !== "queued") return null;
  const pos = status.queue_position;
  if (pos != null && pos >= 1) {
    return pos === 1
      ? "W kolejce — następny na start"
      : `W kolejce — pozycja ${pos}`;
  }
  return "W kolejce";
}
