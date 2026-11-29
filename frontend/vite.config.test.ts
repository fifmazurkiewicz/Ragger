import { describe, expect, it } from "vitest";

function useMockApi(viteMockApi: string | undefined): boolean {
  return viteMockApi === "1";
}

describe("VITE_MOCK_API gating", () => {
  it("enables mock only with explicit VITE_MOCK_API=1", () => {
    expect(useMockApi(undefined)).toBe(false);
    expect(useMockApi("0")).toBe(false);
    expect(useMockApi("1")).toBe(true);
  });
});
