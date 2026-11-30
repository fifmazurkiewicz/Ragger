import type { GoldenPlaygroundDraft } from "./buildGoldenPlaygroundDraft";

const STORAGE_KEY = "ragger.golden_playground_drafts.v1";
const MAX_ROWS = 40;

export function readGoldenPlaygroundDrafts(): GoldenPlaygroundDraft[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isDraftRow);
  } catch {
    return [];
  }
}

function isDraftRow(value: unknown): value is GoldenPlaygroundDraft {
  if (!value || typeof value !== "object") return false;
  const row = value as GoldenPlaygroundDraft;
  return (
    row.version === "playground-draft-v1" &&
    typeof row.trace_id === "string" &&
    typeof row.saved_at === "string" &&
    row.case &&
    typeof row.case.id === "string"
  );
}

export function saveGoldenPlaygroundDraft(draft: GoldenPlaygroundDraft): void {
  const rows = [
    draft,
    ...readGoldenPlaygroundDrafts().filter(
      (row) => row.case.id !== draft.case.id,
    ),
  ].slice(0, MAX_ROWS);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(rows));
}
