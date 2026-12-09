const PREFIX = "ragger.ui.details.";

export function readDetailsOpen(
  storageKey: string,
  defaultOpen = false,
): boolean {
  try {
    const raw = localStorage.getItem(PREFIX + storageKey);
    if (raw === null) return defaultOpen;
    return raw === "1";
  } catch {
    return defaultOpen;
  }
}

export function writeDetailsOpen(storageKey: string, open: boolean): void {
  try {
    localStorage.setItem(PREFIX + storageKey, open ? "1" : "0");
  } catch {
    /* private mode / quota */
  }
}

export const DETAILS_STORAGE_KEYS = {
  acl: "acl",
  searchFunnel: "search.funnel",
  searchFeedback: "search.feedback",
  searchStage: (stage: string) => `search.stage.${stage}`,
  queryPipeline: "query.pipeline",
  resultsSection: (prefix: "search" | "answer") => `${prefix}.documents`,
  resultDoc: (prefix: "search" | "answer", id: string) => `${prefix}.doc.${id}`,
  answerBody: "answer.body",
  answerFunnel: "answer.funnel",
  answerFeedback: "answer.feedback",
  answerOperator: "answer.operator",
} as const;
