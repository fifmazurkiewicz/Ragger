import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { AnswerFeature } from "./AnswerFeature";

const base = {
  query: "pytanie",
  onQueryChange: () => {},
  onAnswer: () => {},
  answerError: null,
  fragments: [],
  answer: null,
  answerStreamText: "",
  traceId: null,
};

afterEach(() => cleanup());

describe("AnswerFeature stub UX", () => {
  it("shows retrieval status while busy", () => {
    render(<AnswerFeature {...base} answerBusy answerPhase="retrieval" />);
    expect(screen.getByRole("status").textContent).toMatch(/fragmentów/);
  });

  it("shows error alert with retry hint", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy={false}
        answerPhase="idle"
        answerError="Indeks wyszukiwania niedostępny"
      />,
    );
    expect(screen.getByRole("alert").textContent).toMatch(/Nie udało się/);
    expect(screen.getByText(/spróbuj ponownie/i)).toBeTruthy();
  });

  it("renders streamed partial text", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy
        answerPhase="generating"
        answerStreamText="Część "
      />,
    );
    expect(screen.getByText(/^Część/)).toBeTruthy();
  });
});
