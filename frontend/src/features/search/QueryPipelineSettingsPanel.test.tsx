import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryPipelineSettingsPanel } from "./QueryPipelineSettingsPanel";
import { DEFAULT_QUERY_PIPELINE } from "./queryPipelineSettings";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

describe("QueryPipelineSettingsPanel", () => {
  it("shows validation when both BM25 and kNN are off", () => {
    const onChange = vi.fn();
    render(
      <QueryPipelineSettingsPanel
        settings={{
          ...DEFAULT_QUERY_PIPELINE,
          stages: { bm25: false, knn: false, drex: true, rerank: true },
        }}
        onChange={onChange}
      />,
    );
    fireEvent.click(screen.getByText("Ustawienia zapytania"));
    expect(screen.getByRole("alert").textContent).toMatch(/BM25 lub kNN/);
  });

  it("exposes gemini model select for gemini_decisions", () => {
    const onChange = vi.fn();
    render(
      <QueryPipelineSettingsPanel
        settings={{
          ...DEFAULT_QUERY_PIPELINE,
          decider: "gemini_decisions",
        }}
        onChange={onChange}
      />,
    );
    fireEvent.click(screen.getByText("Ustawienia zapytania"));
    const select = screen.getByDisplayValue(
      "google/gemini-decision-1",
    ) as HTMLSelectElement;
    expect(select.value).toBe("google/gemini-decision-1");
    fireEvent.change(select, { target: { value: "liquid/d1.2" } });
    expect(onChange).toHaveBeenCalled();
  });
});
