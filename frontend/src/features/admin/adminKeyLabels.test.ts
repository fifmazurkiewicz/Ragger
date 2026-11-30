import { describe, expect, it } from "vitest";
import { formatAdminScopes, isAdminKeyActive } from "./adminKeyLabels";

describe("adminKeyLabels", () => {
  it("formats scopes", () => {
    expect(formatAdminScopes(["read", "write"])).toBe("read, write");
  });

  it("treats null revoked_at as active", () => {
    expect(isAdminKeyActive(null)).toBe(true);
  });

  it("treats past revoked_at as inactive", () => {
    expect(isAdminKeyActive("2020-01-01T00:00:00Z")).toBe(false);
  });
});
