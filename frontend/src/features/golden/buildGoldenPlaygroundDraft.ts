import type { Fragment } from "../../api/types";
import { langfuseTraceUrl } from "../../lib/langfuseTraceLink";
import type { SearchFeedbackVote } from "../search/searchFeedbackStorage";

export const GOLDEN_PLAYGROUND_DRAFT_VERSION = "playground-draft-v1" as const;

export type GoldenPlaygroundDraft = {
  version: typeof GOLDEN_PLAYGROUND_DRAFT_VERSION;
  saved_at: string;
  trace_id: string;
  langfuse_url: string | null;
  source: "search" | "answer";
  feedback_vote: SearchFeedbackVote | null;
  case: {
    id: string;
    query: string;
    groups: string[];
    query_class: string;
    kind: "prose";
    expected_evidence: Array<{ doc: string; page: number; quote: string }>;
    expected_facts: string[];
    reference_answer: string;
    must_abstain: boolean;
    tags: string[];
  };
  review_note: string;
  /** Pola do uzupełnienia przed wstawieniem do `candidates.yaml`. */
  incomplete: string[];
};

function slugTrace(traceId: string): string {
  const slug = traceId
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
  return slug || "draft";
}

export function clipQuote(text: string, max = 400): string {
  const compact = text.replace(/\s+/g, " ").trim();
  if (compact.length <= max) return compact;
  return `${compact.slice(0, max - 1)}…`;
}

export function buildGoldenPlaygroundDraft({
  traceId,
  query,
  queryClass,
  fragment,
  source,
  feedbackVote,
  referenceAnswerHint = "",
}: {
  traceId: string;
  query: string;
  queryClass: string;
  fragment: Fragment;
  source: "search" | "answer";
  feedbackVote: SearchFeedbackVote | null;
  referenceAnswerHint?: string;
}): GoldenPlaygroundDraft {
  const trimmed = query.trim();
  const quote = clipQuote(fragment.text);
  const incomplete: string[] = [];
  if (!referenceAnswerHint.trim()) {
    incomplete.push("reference_answer");
  }
  incomplete.push("expected_facts");
  incomplete.push("kind (domyślnie prose)");
  incomplete.push("walidacja w ragger-bench review");

  const note =
    "Szkic z UI-05 — uzupełnij fakty i odpowiedź odniesienia, potem wklej do " +
    "`bench/golden/candidates.yaml` lub użyj `uv run ragger-bench review`.";

  return {
    version: GOLDEN_PLAYGROUND_DRAFT_VERSION,
    saved_at: new Date().toISOString(),
    trace_id: traceId,
    langfuse_url: langfuseTraceUrl(traceId),
    source,
    feedback_vote: feedbackVote,
    case: {
      id: `playground-${slugTrace(traceId)}`,
      query: trimmed,
      groups: ["banki-toip"],
      query_class: queryClass || "retrieve",
      kind: "prose",
      expected_evidence: [
        {
          doc: fragment.doc_id,
          page: fragment.page ?? 1, // DOCX bez stron: placeholder do ręcznej korekty
          quote: quote.length >= 8 ? quote : `${quote} (uzupełnij cytat)`,
        },
      ],
      expected_facts: [],
      reference_answer: referenceAnswerHint.trim(),
      must_abstain: false,
      tags: ["playground", source],
    },
    review_note: note,
    incomplete,
  };
}

export function downloadGoldenDraftJson(
  draft: GoldenPlaygroundDraft,
  filename?: string,
): void {
  const name =
    filename ??
    `golden-playground-${draft.case.id.replace(/[^a-z0-9-]+/gi, "-")}.json`;
  const blob = new Blob([`${JSON.stringify(draft, null, 2)}\n`], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.rel = "noopener";
  anchor.click();
  URL.revokeObjectURL(url);
}
