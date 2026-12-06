import { describe, expect, it } from "vitest";
import { formatAnswerDegradedNote } from "./answerVoiceLabels";

describe("formatAnswerDegradedNote", () => {
  it("returns null for empty degraded list", () => {
    expect(formatAnswerDegradedNote([])).toBeNull();
  });

  it("maps known voice codes to Polish operator labels", () => {
    expect(formatAnswerDegradedNote(["answer_timeout"])).toMatch(/Budżet tury/);
    expect(formatAnswerDegradedNote(["answer_unavailable"])).toMatch(
      /LLM niedostępny/,
    );
  });

  it("falls back to raw code for unknown keys", () => {
    expect(formatAnswerDegradedNote(["custom_flag"])).toBe("custom_flag");
  });
});
