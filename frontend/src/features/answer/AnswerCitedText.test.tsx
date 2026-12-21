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

describe("AnswerCitedText attribution", () => {
  const source = {
    citation: 1,
    chunk_id: "c1",
    doc_id: "d1",
    title: "Tabela opłat",
    page: 1,
  };
  const render1 = (
    url: string | null | undefined,
    text = "Na podstawie Tabela opłat, opłata wynosi 5 zł [1].",
  ) =>
    render(
      <AnswerCitedText
        text={text}
        sources={[source]}
        attribution={[{ title: "Tabela opłat", url }]}
        fragments={[]}
        activeCitation={null}
        onCitationClick={() => undefined}
      />,
    );

  it("renders the title as a link to the source url", () => {
    const { container } = render1("https://www.pkobp.pl/a.pdf");
    const link = screen.getByRole("link", { name: "Tabela opłat" });
    expect(link.getAttribute("href")).toBe("https://www.pkobp.pl/a.pdf");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(container.textContent).toBe(
      "Na podstawie Tabela opłat, opłata wynosi 5 zł [1].",
    );
    expect(screen.getByRole("button", { name: /Źródło \[1\]/ })).toBeTruthy();
  });

  it("keeps the title as plain text without a url", () => {
    const { container } = render1(null);
    expect(screen.queryByRole("link")).toBeNull();
    expect(container.textContent).toContain("Na podstawie Tabela opłat,");
  });

  it("never links a non-http url", () => {
    render1("javascript:alert(1)");
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("leaves text untouched when it does not carry the attribution", () => {
    const { container } = render1(
      "https://x.pl/a.pdf",
      "Opłata wynosi 5 zł [1].",
    );
    expect(screen.queryByRole("link")).toBeNull();
    expect(container.textContent).toBe("Opłata wynosi 5 zł [1].");
  });
});
