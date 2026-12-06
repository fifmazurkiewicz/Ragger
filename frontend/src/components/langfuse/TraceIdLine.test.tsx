import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TraceIdLine } from "./TraceIdLine";

describe("TraceIdLine", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_LANGFUSE_PUBLIC_KEY", "pk-lf-test");
    vi.stubEnv("VITE_LANGFUSE_BASE_URL", "https://cloud.langfuse.com");
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    cleanup();
  });

  it("renders Langfuse link when trace id and key are present", () => {
    render(<TraceIdLine traceId="tr_xyz" />);
    const link = screen.getByRole("link", { name: "Otwórz w Langfuse" });
    expect(link.getAttribute("href")).toBe(
      "https://cloud.langfuse.com/trace/tr_xyz",
    );
    expect(link.getAttribute("target")).toBe("_blank");
  });

  it("hides link without public key", () => {
    vi.stubEnv("VITE_LANGFUSE_PUBLIC_KEY", "");
    render(<TraceIdLine traceId="tr_xyz" />);
    expect(
      screen.queryByRole("link", { name: "Otwórz w Langfuse" }),
    ).toBeNull();
    expect(screen.getByText(/trace_id:/)).toBeTruthy();
  });
});
