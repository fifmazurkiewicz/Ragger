import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AnswerSource, Fragment } from "../../api/types";
import { AnswerReadAloudPanel } from "./AnswerReadAloudPanel";

const sources: AnswerSource[] = [
  {
    citation: 1,
    chunk_id: "c1",
    doc_id: "d1",
    title: "Regulamin",
    page: 2,
  },
];

const fragments: Fragment[] = [
  {
    rank: 1,
    chunk_id: "c1",
    doc_id: "d1",
    title: "Regulamin",
    page: 2,
    text: "Opłata miesięczna wynosi 15 złotych.",
    score: 1,
    source: { label: "Regulamin · s. 2" },
  },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("AnswerReadAloudPanel", () => {
  it("renders locator shortcut and read control", () => {
    render(
      <AnswerReadAloudPanel
        text="Koszt to 15 zł [1]."
        sources={sources}
        fragments={fragments}
        onLocatorClick={() => {}}
      />,
    );
    expect(
      screen.getByRole("button", { name: /Odczytaj odpowiedź/i }),
    ).toBeTruthy();
    expect(screen.getByText(/\[1\] Regulamin, str\. 2/)).toBeTruthy();
    expect(screen.getByText(/Opłata miesięczna/)).toBeTruthy();
    expect(screen.getByText(/Podgląd do mowy/)).toBeTruthy();
    expect(screen.getByText(/Koszt to 15 zł\./)).toBeTruthy();
  });

  it("invokes Web Speech when available", () => {
    const speak = vi.fn();
    const cancel = vi.fn();
    vi.stubGlobal("speechSynthesis", { speak, cancel });
    const Utterance = vi.fn(function (
      this: SpeechSynthesisUtterance,
      t: string,
    ) {
      this.text = t;
    });
    vi.stubGlobal("SpeechSynthesisUtterance", Utterance);

    render(
      <AnswerReadAloudPanel
        text="Wynik [1] jest poprawny."
        sources={sources}
        fragments={fragments}
      />,
    );
    fireEvent.click(
      screen.getByRole("button", { name: /Odczytaj odpowiedź/i }),
    );
    expect(cancel).toHaveBeenCalled();
    expect(Utterance).toHaveBeenCalledWith("Wynik jest poprawny.");
    expect(speak).toHaveBeenCalled();
  });
});
