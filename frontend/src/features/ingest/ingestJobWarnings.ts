import type { IngestJobTrace } from "../../api/types";

/** Unikalne ostrzeżenia ze wszystkich kroków śladu ingestu (kolejność pierwszego wystąpienia). */
export function ingestJobWarnings(
  trace: IngestJobTrace | null | undefined,
): string[] {
  if (!trace?.steps.length) return [];
  const seen = new Set<string>();
  const out: string[] = [];
  for (const step of trace.steps) {
    for (const w of step.warnings) {
      const trimmed = w.trim();
      if (!trimmed || seen.has(trimmed)) continue;
      seen.add(trimmed);
      out.push(trimmed);
    }
  }
  return out;
}
