import { describe, expect, it } from "vitest";
import {
  answerAbstainKind,
  isCanonicalRefusal,
} from "./answerAbstainPresentation";

describe("answerAbstainKind", () => {
  it("returns none when not abstaining", () => {
    expect(answerAbstainKind(false, "Nie wiem.")).toBe("none");
  });

  it("classifies canonical refusal", () => {
    expect(answerAbstainKind(true, "Nie wiem.")).toBe("refusal");
    expect(answerAbstainKind(true, "  nie wiem.  ")).toBe("refusal");
    expect(isCanonicalRefusal("NIE WIEM.")).toBe(true);
  });

  it("classifies clarifying questions", () => {
    expect(
      answerAbstainKind(
        true,
        "Fragmenty podają różne opłaty. O którą sytuację chodzi?",
      ),
    ).toBe("clarify");
  });
});
