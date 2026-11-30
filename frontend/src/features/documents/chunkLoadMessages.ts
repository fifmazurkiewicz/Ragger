import { HttpError } from "../../api/http";

export type ChunksLoadIssue = "pending_ingest" | "in_trash" | "other";

export function chunksLoadIssueFromError(error: unknown): {
  message: string;
  issue: ChunksLoadIssue | null;
} {
  if (error instanceof HttpError && error.status === 409) {
    const code = error.body?.error;
    if (code === "document_in_trash") {
      return {
        issue: "in_trash",
        message:
          "Dokument jest w koszu — chunki są niedostępne. Przywróć go z zakładki Kosz, aby je zobaczyć.",
      };
    }
    if (code === "document_not_ready") {
      return {
        issue: "pending_ingest",
        message:
          "Dokument w trakcie przetwarzania — chunki będą dostępne po zakończeniu ingestu.",
      };
    }
  }
  const message =
    error instanceof Error ? error.message : "Nie udało się pobrać chunków.";
  return {
    message,
    issue: error instanceof HttpError ? "other" : null,
  };
}
