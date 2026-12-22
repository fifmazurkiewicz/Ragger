import { describe, expect, it } from "vitest";
import type { AnswerSource, Fragment } from "../../api/types";
import {
  answerTextForSpeech,
  answerTextHasCitationMarkers,
  buildAnswerSourceLocators,
  clipLocatorQuote,
  formatAnswerSourceLocator,
} from "./answerSourceLocators";

const fragment: Fragment = {
  rank: 1,
  chunk_id: "c1",
  doc_id: "d1",
  title: "Taryfa",
  page: 4,
  text: "  Limit debetowy   wynosi 500 zł.  ",
  score: 0.9,
  source: { label: "Taryfa · s. 4" },
};

const source: AnswerSource = {
  citation: 1,
  chunk_id: "c1",
  doc_id: "d1",
  title: "Taryfa",
  page: 4,
};

describe("answerTextHasCitationMarkers", () => {
  it("detects [n] markers in answer text", () => {
    expect(answerTextHasCitationMarkers("Kwota [1] jest poprawna.")).toBe(true);
    expect(answerTextHasCitationMarkers("Kwota jest poprawna.")).toBe(false);
  });
});

describe("answerTextForSpeech", () => {
  it("reads a title link as its label, never the url", () => {
    expect(
      answerTextForSpeech(
        "Jak podaje [Tabela opłat](https://www.pkobp.pl/a.pdf), opłata to 5 zł [1].",
      ),
    ).toBe("Jak podaje Tabela opłat, opłata to 5 zł .".replace(" .", "."));
  });

  it("strips citation markers for TTS", () => {
    expect(
      answerTextForSpeech("Opłata wynosi 10 zł [1], zgodnie z taryfą."),
    ).toBe("Opłata wynosi 10 zł, zgodnie z taryfą.");
  });
});

describe("buildAnswerSourceLocators", () => {
  it("maps sources to clipped quotes from fragments", () => {
    const rows = buildAnswerSourceLocators([source], [fragment]);
    expect(rows).toHaveLength(1);
    expect(rows[0].quote).toBe("Limit debetowy wynosi 500 zł.");
    expect(formatAnswerSourceLocator(rows[0])).toBe("[1] Taryfa, str. 4");
  });
});

describe("clipLocatorQuote", () => {
  it("truncates long quotes", () => {
    const long = "a".repeat(200);
    expect(clipLocatorQuote(long, 20)).toBe(`${"a".repeat(19)}…`);
  });
});
