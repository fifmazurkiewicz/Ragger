import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnswerCitedText } from "./AnswerCitedText";

afterEach(() => cleanup());

describe("AnswerCitedText", () => {
  it("renders clickable citation buttons", () => {
    const onClick = vi.fn();
    render(
      <AnswerCitedText
        text="Koszt to 10 zł [1]."
        sources={[
          {
            citation: 1,
            chunk_id: "c1",
            doc_id: "d1",
            title: "Regulamin",
            page: 3,
          },
        ]}
        fragments={[]}
        activeCitation={null}
        onCitationClick={onClick}
      />,
    );
    const btn = screen.getByRole("button", { name: /Źródło \[1\]/ });
    fireEvent.click(btn);
    expect(onClick).toHaveBeenCalledWith(1);
  });
});
