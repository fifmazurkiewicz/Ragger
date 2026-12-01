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

  it("shows readable Nie wiem instead of abstain badge", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy={false}
        answerPhase="ready"
        answer={{ text: "Nie wiem.", abstain: true }}
      />,
    );
    expect(screen.getByText("Nie wiem", { selector: "span" })).toBeTruthy();
    expect(screen.queryByText("abstain")).toBeNull();
    expect(screen.getByText("Nie wiem.")).toBeTruthy();
  });

  it("explains refusal when fragments were retrieved", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy={false}
        answerPhase="ready"
        fragments={[
          {
            chunk_id: "a",
            rank: 1,
            doc_id: "d",
            title: "Doc",
            page: 1,
            text: "x",
            score: 0.9,
            source: { label: "test" },
          },
        ]}
        answer={{ text: "Nie wiem.", abstain: true }}
      />,
    );
    expect(screen.getByText(/Znaleziono fragmenty/i)).toBeTruthy();
  });

  it("shows empty-retrieval hint under fragment list", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy={false}
        answerPhase="ready"
        answer={{ text: "Nie wiem.", abstain: true }}
      />,
    );
    expect(screen.getByText(/etapie wyszukiwania/i)).toBeTruthy();
  });

  it("warns on trailing Nie wiem with fragments", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy={false}
        answerPhase="ready"
        fragments={[
          {
            chunk_id: "a",
            rank: 1,
            doc_id: "d",
            title: "Doc",
            page: 1,
            text: "x",
            score: 0.9,
            source: { label: "test" },
          },
        ]}
        answer={{
          text: "Fragment mówi o 0 zł. Nie wiem.",
          abstain: true,
        }}
      />,
    );
    expect(screen.getByText(/kończy się „Nie wiem”/i)).toBeTruthy();
  });

  it("warns when clarify mixes product question with rates", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy={false}
        answerPhase="ready"
        answer={{
          text: "O jakiej karcie chodzi? Przykład: 4% i 3,5%.",
          abstain: true,
        }}
      />,
    );
    expect(screen.getByText(/łączy dopytanie o produkt/i)).toBeTruthy();
  });

  it("marks clarifying abstain as Dopytanie", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy={false}
        answerPhase="ready"
        answer={{
          text: "O którą sytuację chodzi — w kraju czy za granicą?",
          abstain: true,
        }}
      />,
    );
    expect(screen.getByRole("heading", { name: "Dopytanie" })).toBeTruthy();
    expect(screen.getByText("Dopytanie", { selector: "span" })).toBeTruthy();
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

  it("shows read-aloud under abstain answers without citation sources (G1)", () => {
    render(
      <AnswerFeature
        {...base}
        answerBusy={false}
        answerPhase="ready"
        answer={{ text: "Nie wiem.", abstain: true }}
      />,
    );
    expect(
      screen.getByRole("button", { name: /Odczytaj odpowiedź/i }),
    ).toBeTruthy();
  });
});
