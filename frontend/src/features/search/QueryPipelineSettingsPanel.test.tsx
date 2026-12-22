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

describe("decision threshold field (D-141)", () => {
  const open = (settings = DEFAULT_QUERY_PIPELINE, onChange = vi.fn()) => {
    render(
      <QueryPipelineSettingsPanel settings={settings} onChange={onChange} />,
    );
    fireEvent.click(screen.getByText("Ustawienia zapytania"));
    return onChange;
  };

  it("shows the labelled field with range, step and default 0.75", () => {
    open();
    const input = screen.getByLabelText(
      "Próg trafności Gemini Decisions",
    ) as HTMLInputElement;
    expect(input.value).toBe("0.75");
    expect(input.min).toBe("0");
    expect(input.max).toBe("1");
    expect(input.step).toBe("0.05");
    expect(input.disabled).toBe(false);
    expect(screen.getByText(/Wyżej = mniej, ale pewniejszych/)).toBeTruthy();
  });

  it("reports the typed value", () => {
    const onChange = open();
    fireEvent.change(screen.getByLabelText("Próg trafności Gemini Decisions"), {
      target: { value: "0.9" },
    });
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ decisionThreshold: 0.9 }),
    );
  });

  it("is disabled when the decider is off", () => {
    open({ ...DEFAULT_QUERY_PIPELINE, decider: "none" });
    expect(
      (
        screen.getByLabelText(
          "Próg trafności Gemini Decisions",
        ) as HTMLInputElement
      ).disabled,
    ).toBe(true);
  });

  it("flags a value outside 0–1", () => {
    open({ ...DEFAULT_QUERY_PIPELINE, decisionThreshold: 1.5 });
    expect(screen.getByRole("alert").textContent).toMatch(/od 0 do 1/);
  });
});
