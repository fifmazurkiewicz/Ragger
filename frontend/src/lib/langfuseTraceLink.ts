/** Langfuse Cloud EU default — zgodnie z `.env.example` (`LANGFUSE_BASE_URL`). */
export const LANGFUSE_DEFAULT_BASE_URL = "https://cloud.langfuse.com";

function langfuseBaseUrl(): string {
  const raw = import.meta.env.VITE_LANGFUSE_BASE_URL?.trim();
  return (raw || LANGFUSE_DEFAULT_BASE_URL).replace(/\/$/, "");
}

export function langfusePublicKeyConfigured(): boolean {
  return Boolean(import.meta.env.VITE_LANGFUSE_PUBLIC_KEY?.trim());
}

/** URL śladu w Langfuse UI; `null` gdy brak klucza, trace lub mock. */
export function langfuseTraceUrl(traceId: string): string | null {
  const id = traceId.trim();
  if (!id || id.startsWith("mock_") || !langfusePublicKeyConfigured()) {
    return null;
  }
  return `${langfuseBaseUrl()}/trace/${encodeURIComponent(id)}`;
}
