export const DEGRADED_LABELS: Record<string, string> = {
  router_timeout: "Router: limit czasu",
  embedding_unavailable: "Embeddingi niedostępne (brak kNN)",
  drex_skipped: "Etap decyzji (Drex) pominięty",
  gemini_decisions_skipped: "Gemini decisions pominięty",
  rerank_skipped: "Rerank pominięty",
};

export const DIAGNOSTIC_PREF_KEY = "ragger.diagnosticMode";

export function readDiagnosticPref(): boolean {
  try {
    return localStorage.getItem(DIAGNOSTIC_PREF_KEY) === "1";
  } catch {
    return false;
  }
}
