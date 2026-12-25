import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import App from "../../App";
import { SearchSimplyPage } from "./SearchSimplyPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const RESULT = {
  trace_id: "tr_simply",
  query_class: "retrieve",
  abstain: false,
  degraded: [],
  results: [
    {
      rank: 1,
      chunk_id: "c1",
      doc_id: "d1",
      title: "Taryfa opłat",
      page: 4,
      section: "Karty",
      score: 0.9,
      text: "<b>Opłata 0 zł</b>",
      source: { label: "Taryfa opłat, s. 4" },
    },
  ],
  timings_ms: {
    embedding: 11,
    knn: 22,
    bm25: 33,
    bm25_knn: 40,
    rrf: 2,
    gemini_decisions: 300,
    rerank: 210,
    total: 600,
  },
};

function sse(candidates: number, result: object = RESULT): Response {
  const stage = {
    stage: "gemini_decisions",
    elapsed_ms: 300,
    candidates,
    threshold: 0.55,
  };
  return new Response(
    `event: stage\ndata: ${JSON.stringify(stage)}\n\nevent: result\ndata: ${JSON.stringify(result)}\n\n`,
    { headers: { "content-type": "text/event-stream" } },
  );
}

function stubFetch(reply: (url: string) => Response) {
  const fetchMock = vi.fn<
    (url: string, init?: RequestInit) => Promise<Response>
  >((url) => Promise.resolve(reply(url)));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function ask(question = "ile kosztuje karta") {
  fireEvent.change(screen.getByLabelText(/pytanie \(już przepisane\)/i), {
    target: { value: question },
  });
  fireEvent.click(
    screen.getByRole("button", { name: /szukaj jak simplybot/i }),
  );
}

it("sends the same request SimplyBot sends, without a key in the browser", async () => {
  const fetchMock = stubFetch(() => sse(12));
  render(<SearchSimplyPage groups={[]} />);
  ask("  ile kosztuje karta  ");
  await screen.findByText(/Taryfa opłat/);

  expect(fetchMock).toHaveBeenCalledTimes(1);
  const [url, init] = fetchMock.mock.calls[0];
  expect(url).toBe("/v1/simplybot/search?debug=true");
  expect(JSON.parse(String(init?.body))).toEqual({
    query: "ile kosztuje karta",
    scope: { group_ids: ["simplybot"] },
    top_k: 10,
    pipeline: { decision_threshold: 0.55 },
  });
  expect(JSON.stringify(init?.headers)).not.toMatch(/authorization/i);
});

it("sends the edited group list, including a ticked account group", async () => {
  const fetchMock = stubFetch(() => sse(12));
  render(<SearchSimplyPage groups={[{ group_id: "g-bank", name: "Bank" }]} />);
  fireEvent.click(screen.getByRole("checkbox", { name: "Bank" }));
  ask();
  await screen.findByText(/Taryfa opłat/);
  expect(
    JSON.parse(String(fetchMock.mock.calls[0][1]?.body)).scope.group_ids,
  ).toEqual(["simplybot", "g-bank"]);
});

it("renders stage times, trace id and fragment text as plain text", async () => {
  stubFetch(() => sse(12));
  render(<SearchSimplyPage groups={[]} />);
  ask();
  const table = await screen.findByRole("table", { name: /etapy/i });
  for (const value of ["11 ms", "22 ms", "33 ms", "210 ms", "600 ms"]) {
    expect(within(table).getByText(value)).toBeTruthy();
  }
  expect(screen.getByText(/tr_simply/)).toBeTruthy();
  expect(screen.getByText(/strona: 4 · sekcja: Karty/)).toBeTruthy();
  expect(screen.getByText("<b>Opłata 0 zł</b>")).toBeTruthy();
  expect(screen.queryByText(/mniej kandydatów/)).toBeNull();
});

it("says rerank was skipped when fewer candidates than top_k survived", async () => {
  stubFetch(() => sse(3));
  render(<SearchSimplyPage groups={[]} />);
  ask();
  expect(
    await screen.findByText("pominięty — mniej kandydatów niż top_k (3 < 10)"),
  ).toBeTruthy();
});

it("compares both endpoints and keeps one column when the other fails", async () => {
  const fetchMock = stubFetch((url) =>
    url.startsWith("/v1/simplybot/")
      ? sse(3)
      : new Response(JSON.stringify({ error: "forbidden_group" }), {
          status: 403,
        }),
  );
  render(<SearchSimplyPage groups={[]} />);
  fireEvent.change(screen.getByLabelText(/pytanie \(już przepisane\)/i), {
    target: { value: "opłaty" },
  });
  fireEvent.click(screen.getByRole("button", { name: /porównaj/i }));

  const other = await screen.findByRole("region", {
    name: "Wyniki /v1/search",
  });
  expect(within(other).getByRole("alert").textContent).toMatch(
    /forbidden_group/,
  );
  const simply = screen.getByRole("region", {
    name: "Wyniki /v1/simplybot/search",
  });
  expect(within(simply).getByText(/Taryfa opłat/)).toBeTruthy();
  const [first, second] = fetchMock.mock.calls;
  expect(second[1]?.body).toBe(first[1]?.body);
});

it("does not call the paid search for an empty question, no group or bad top_k", () => {
  const fetchMock = stubFetch(() => sse(1));
  render(<SearchSimplyPage groups={[]} />);
  const button = screen.getByRole<HTMLButtonElement>("button", {
    name: /szukaj jak simplybot/i,
  });
  expect(button.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/pytanie \(już przepisane\)/i), {
    target: { value: "opłaty" },
  });
  fireEvent.change(screen.getByLabelText(/^top_k/), {
    target: { value: "31" },
  });
  expect(button.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/^top_k/), {
    target: { value: "10" },
  });
  fireEvent.change(screen.getByLabelText(/grupy dokumentów \(/i), {
    target: { value: " , " },
  });
  expect(button.disabled).toBe(true);
  expect(fetchMock).not.toHaveBeenCalled();
});

it("is reachable from the main navigation", () => {
  stubFetch(() => new Response("{}", { status: 404 }));
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Sekcja Search Simply" }));
  expect(screen.getByRole("heading", { name: "Search Simply" })).toBeTruthy();
});
