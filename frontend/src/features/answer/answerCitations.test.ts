import { describe, expect, it } from "vitest";
import {
  answerSourceAnchorId,
  citationAriaLabel,
  splitAnswerCitations,
} from "./answerCitations";

describe("splitAnswerCitations", () => {
  it("splits bracketed citation markers", () => {
    expect(
      splitAnswerCitations("Opłata wynosi 10 zł [1] i 15 zł [2]."),
    ).toEqual([
      { kind: "text", value: "Opłata wynosi 10 zł " },
      { kind: "citation", value: "[1]", citation: 1 },
      { kind: "text", value: " i 15 zł " },
      { kind: "citation", value: "[2]", citation: 2 },
      { kind: "text", value: "." },
    ]);
  });
});

describe("citationAriaLabel", () => {
  it("prefers answer sources over fragments", () => {
    const label = citationAriaLabel(
      1,
      [
        {
          citation: 1,
          chunk_id: "c1",
          doc_id: "d1",
          title: "Regulamin",
          page: 4,
        },
      ],
      [],
    );
    expect(label).toContain("Regulamin");
    expect(label).toContain("4");
  });
});

describe("answerSourceAnchorId", () => {
  it("returns stable anchor id", () => {
    expect(answerSourceAnchorId(3)).toBe("answer-source-3");
  });
});
