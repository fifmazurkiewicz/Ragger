import { describe, expect, it } from "vitest";
import {
  answerAbstainKind,
  answerFragmentsEmptyHint,
  answerRefusalCallout,
  hasTrailingCanonicalRefusal,
  isCanonicalRefusal,
  isDisambiguationMixedWithRates,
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

describe("answerRefusalCallout", () => {
  it("distinguishes empty retrieval from weak context", () => {
    expect(answerRefusalCallout(0)).toMatch(/przed modelem/i);
    expect(answerRefusalCallout(3)).toMatch(/Znaleziono fragmenty/i);
  });
});

describe("hasTrailingCanonicalRefusal", () => {
  it("detects trailing refusal with body text", () => {
    expect(
      hasTrailingCanonicalRefusal("Opłata 0 zł za granicę. Nie wiem."),
    ).toBe(true);
    expect(hasTrailingCanonicalRefusal("Nie wiem.")).toBe(false);
  });
});

describe("answerFragmentsEmptyHint", () => {
  it("returns hint for refusal without fragments", () => {
    expect(answerFragmentsEmptyHint("refusal", 0, true)).toMatch(
      /wyszukiwania/i,
    );
    expect(answerFragmentsEmptyHint("refusal", 2, true)).toBeUndefined();
  });
});

describe("isDisambiguationMixedWithRates", () => {
  it("flags G1-style product clarify with rates", () => {
    expect(
      isDisambiguationMixedWithRates(
        "O jakiej karcie chodzi? Visa ma 4%, Inteligo 3,5%.",
      ),
    ).toBe(true);
    expect(
      isDisambiguationMixedWithRates(
        "O jakie konto pytasz? Konto za Zero 0 zł, inne 19,99 zł.",
      ),
    ).toBe(true);
  });

  it("ignores rates without product disambiguation", () => {
    expect(isDisambiguationMixedWithRates("Przelew kosztuje 4,99 zł.")).toBe(
      false,
    );
  });
});
