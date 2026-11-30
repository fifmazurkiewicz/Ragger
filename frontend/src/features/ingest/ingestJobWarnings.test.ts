import { describe, expect, it } from "vitest";
import { ingestJobWarnings } from "./ingestJobWarnings";

describe("ingestJobWarnings", () => {
  it("deduplicates warnings across steps", () => {
    expect(
      ingestJobWarnings({
        steps: [
          {
            stage: "parsing",
            duration_ms: 1,
            metrics: {},
            warnings: ["Strony bez tekstu", "dup"],
          },
          {
            stage: "chunking",
            duration_ms: 2,
            metrics: {},
            warnings: ["dup", "Inne"],
          },
        ],
      }),
    ).toEqual(["Strony bez tekstu", "dup", "Inne"]);
  });

  it("returns empty when no trace", () => {
    expect(ingestJobWarnings(null)).toEqual([]);
  });
});
