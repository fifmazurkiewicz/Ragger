import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { langfuseTraceUrl } from "./langfuseTraceLink";

describe("langfuseTraceUrl", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_LANGFUSE_PUBLIC_KEY", "pk-lf-test");
    vi.stubEnv("VITE_LANGFUSE_BASE_URL", "https://cloud.langfuse.com");
  });

  afterEach(() => vi.unstubAllEnvs());

  it("builds trace URL from LANGFUSE_BASE_URL pattern", () => {
    expect(langfuseTraceUrl("abc123")).toBe(
      "https://cloud.langfuse.com/trace/abc123",
    );
  });

  it("returns null without configured public key", () => {
    vi.stubEnv("VITE_LANGFUSE_PUBLIC_KEY", "");
    expect(langfuseTraceUrl("abc123")).toBeNull();
  });

  it("returns null for empty or mock trace ids", () => {
    expect(langfuseTraceUrl("")).toBeNull();
    expect(langfuseTraceUrl("mock_abc")).toBeNull();
  });
});
