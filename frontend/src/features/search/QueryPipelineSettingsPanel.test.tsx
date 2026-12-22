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
          stages: { bm25: false, knn: false, rerank: true },
        }}
        onChange={onChange}
      />,
    );
    fireEvent.click(screen.getByText("Ustawienia zapytania"));
    expect(screen.getByRole("alert").textContent).toMatch(/BM25 lub kNN/);
  });

  it("offers only an on/off switch for the Gemini Decisions filter", () => {
    const onChange = vi.fn();
    render(
      <QueryPipelineSettingsPanel
        settings={DEFAULT_QUERY_PIPELINE}
        onChange={onChange}
      />,
    );
    fireEvent.click(screen.getByText("Ustawienia zapytania"));
    expect(screen.queryByRole("radio")).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Gemini Decisions" }));
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ decider: "none" }),
    );
  });
});
