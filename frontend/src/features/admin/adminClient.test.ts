import { describe, expect, it, vi, afterEach } from "vitest";
import { describeAdminHttpError } from "../../api/adminClient";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("describeAdminHttpError", () => {
  it("explains missing admin routes", () => {
    expect(describeAdminHttpError(404)).toMatch(
      /nie jest jeszcze zamontowane/i,
    );
  });
});
