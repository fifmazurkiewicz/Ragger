import { describe, expect, it } from "vitest";
import type { Fragment } from "../../api/types";
import {
  buildGoldenPlaygroundDraft,
  clipQuote,
} from "./buildGoldenPlaygroundDraft";

const fragment: Fragment = {
  rank: 1,
  chunk_id: "c1",
  doc_id: "doc-a",
  title: "T",
  page: 3,
  text: "  Przykładowy cytat z dokumentu.  ",
  score: 0.9,
  source: { label: "T, s. 3" },
};

describe("buildGoldenPlaygroundDraft", () => {
  it("builds slug id and evidence from fragment", () => {
    const draft = buildGoldenPlaygroundDraft({
      traceId: "tr_fb",
      query: "Ile wynosi opłata?",
      queryClass: "retrieve",
      fragment,
      source: "search",
      feedbackVote: "up",
    });
    expect(draft.version).toBe("playground-draft-v1");
    expect(draft.case.id).toBe("playground-tr-fb");
    expect(draft.case.expected_evidence[0]?.doc).toBe("doc-a");
    expect(draft.incomplete).toContain("expected_facts");
    expect(draft.feedback_vote).toBe("up");
  });
});

describe("clipQuote", () => {
  it("normalizes whitespace and respects max length", () => {
    const long = "a".repeat(500);
    expect(clipQuote(long, 400).length).toBe(400);
    expect(clipQuote(fragment.text)).toBe("Przykładowy cytat z dokumentu.");
  });
});
