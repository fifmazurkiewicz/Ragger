export const SEARCH_FEEDBACK_STORAGE_KEY = "ragger.searchFeedback.v1";

export type SearchFeedbackVote = "up" | "down";

export type SearchFeedbackEntry = {
  trace_id: string;
  query: string;
  vote: SearchFeedbackVote;
  saved_at: string;
};

const MAX_ENTRIES = 200;

function readAll(): SearchFeedbackEntry[] {
  try {
    const raw = localStorage.getItem(SEARCH_FEEDBACK_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isEntry);
  } catch {
    return [];
  }
}

function isEntry(value: unknown): value is SearchFeedbackEntry {
  if (typeof value !== "object" || value === null) return false;
  const row = value as Record<string, unknown>;
  return (
    typeof row.trace_id === "string" &&
    typeof row.query === "string" &&
    (row.vote === "up" || row.vote === "down") &&
    typeof row.saved_at === "string"
  );
}

export function readSearchFeedback(traceId: string): SearchFeedbackVote | null {
  const hit = readAll().find((entry) => entry.trace_id === traceId);
  return hit?.vote ?? null;
}

export function saveSearchFeedback(
  entry: Omit<SearchFeedbackEntry, "saved_at">,
): SearchFeedbackEntry {
  const saved: SearchFeedbackEntry = {
    ...entry,
    saved_at: new Date().toISOString(),
  };
  try {
    const next = [
      saved,
      ...readAll().filter((row) => row.trace_id !== entry.trace_id),
    ].slice(0, MAX_ENTRIES);
    localStorage.setItem(SEARCH_FEEDBACK_STORAGE_KEY, JSON.stringify(next));
  } catch {
    /* storage optional */
  }
  return saved;
}
