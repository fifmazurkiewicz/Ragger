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

describe("AnswerCitedText source link", () => {
  const URL_A = "https://www.pkobp.pl/a.pdf";
  const sources = [
    {
      citation: 1,
      chunk_id: "c1",
      doc_id: "d1",
      title: "Tabela opłat",
      page: 1,
      source_url: URL_A,
    },
  ];
  const view = (text: string) =>
    render(
      <AnswerCitedText
        text={text}
        sources={sources}
        fragments={[]}
        activeCitation={null}
        onCitationClick={() => undefined}
      />,
    );

  it("renders a markdown title link to the source url as a link", () => {
    const { container } = view(
      `Zgodnie z regulaminem [Tabela opłat](${URL_A}) opłata wynosi 5 zł [1].`,
    );
    const link = screen.getByRole("link", { name: "Tabela opłat" });
    expect(link.getAttribute("href")).toBe(URL_A);
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(container.textContent).toBe(
      "Zgodnie z regulaminem Tabela opłat opłata wynosi 5 zł [1].",
    );
    expect(screen.getByRole("button", { name: /Źródło \[1\]/ })).toBeTruthy();
  });

  it("does not link a url that is not a source url of the answer", () => {
    const { container } = view("Zob. [coś](https://evil.example/x) [1].");
    expect(screen.queryByRole("link")).toBeNull();
    expect(container.textContent).toContain("[coś](https://evil.example/x)");
  });

  it("shows a plain title when no url is given", () => {
    view("Na podstawie dokumentu „Tabela opłat”, opłata wynosi 5 zł [1].");
    expect(screen.queryByRole("link")).toBeNull();
  });
});
