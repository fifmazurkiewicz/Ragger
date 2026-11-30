import { describe, expect, it } from "vitest";
import { estimateTokenCount } from "./chunkStats";

describe("estimateTokenCount", () => {
  it("returns 0 for empty", () => {
    expect(estimateTokenCount("")).toBe(0);
    expect(estimateTokenCount("   ")).toBe(0);
  });

  it("ceil length/4", () => {
    expect(estimateTokenCount("abcd")).toBe(1);
    expect(estimateTokenCount("abcde")).toBe(2);
  });
});
