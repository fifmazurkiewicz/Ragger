import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { ChatAnswerFeature } from "./ChatAnswerFeature";
import type { AnswerPayload } from "../../api/types";
import { DEFAULT_QUERY_PIPELINE } from "../search/queryPipelineSettings";

const base = {
  auth: { status: "anonymous" as const, user: null },
  conversations: [],
  conversationsLoading: false,
  conversationsError: null,
  activeConversationId: null,
  conversationDetail: null,
  conversationDetailLoading: false,
  onNewConversation: () => {},
  onSelectConversation: () => {},
  onDeleteConversation: () => {},
  query: "",
  onQueryChange: () => {},
  onAnswer: () => {},
  queryPipeline: DEFAULT_QUERY_PIPELINE,
  onQueryPipelineChange: () => {},
  answerStreamTokens: false,
  onAnswerStreamTokensChange: () => {},
  answerBusy: false,
  answerError: null,
  answerPhase: "idle" as const,
  fragments: [],
  answer: null,
  answerStreamText: "",
  traceId: null,
  answerQueryClass: "retrieve",
  answerRewrittenQuery: null,
  answerTimingsMs: {},
  answerDegraded: [],
  pendingQuestion: null,
};

afterEach(() => cleanup());

describe("ChatAnswerFeature stream tokens", () => {
  it("toggles stream tokens preference via checkbox", () => {
    let enabled = false;
    const onChange = (next: boolean) => {
      enabled = next;
    };
    render(
      <ChatAnswerFeature
        {...base}
        answerStreamTokens={enabled}
        onAnswerStreamTokensChange={onChange}
      />,
    );
    const box = screen.getByRole("checkbox", { name: /Stream tokenów/i });
    expect(box).toBeTruthy();
    fireEvent.click(box);
    expect(enabled).toBe(true);
  });
});

describe("ChatAnswerFeature user-facing copy", () => {
  it("hides internal feature identifiers from visible labels", () => {
    render(
      <ChatAnswerFeature
        {...base}
        diagnosticMode={false}
        onDiagnosticModeChange={() => {}}
      />,
    );

    expect(screen.getByText(/Wróć do wcześniejszej rozmowy/i)).toBeTruthy();
    expect(
      screen.getByRole("checkbox", { name: "Tryb diagnostyczny" }),
    ).toBeTruthy();
    expect(screen.queryByText(/UI-09/)).toBeNull();
    expect(screen.queryByText(/IDX-07/)).toBeNull();
  });

  it("keeps internal identifiers in tooltips when diagnostics are visible", () => {
    render(
      <ChatAnswerFeature
        {...base}
        diagnosticMode
        onDiagnosticModeChange={() => {}}
        answerBusy
        answer={{ text: "Test", abstain: false, stub: true }}
        answerSearchTrace={{ bm25: [], knn: [], rrf: [], gemini_decisions: [] }}
      />,
    );

    expect(screen.getByText("Kandydaci na kolejnych etapach")).toBeTruthy();
    expect(screen.getByText("Odpowiedź testowa")).toBeTruthy();
    expect(screen.queryByText(/IDX-07|debug=true|API-02|D-122/)).toBeNull();
  });
});

describe("ChatAnswerFeature G2 abstain UX", () => {
  it("shows empty-retrieval hint under fragment list", () => {
    render(
      <ChatAnswerFeature
        {...base}
        answer={{ text: "Nie wiem.", abstain: true }}
        traceId="trace-empty"
      />,
    );
    expect(screen.getByText(/etapie wyszukiwania/i)).toBeTruthy();
  });
});

describe("ChatAnswerFeature voice UX", () => {
  it("shows read-aloud under stored turn answer without sources", () => {
    render(
      <ChatAnswerFeature
        {...base}
        conversationDetail={{
          conversation: {
            conversation_id: "c1",
            title: "Test",
            turns: 1,
            created_at: "2026-12-01T09:59:00Z",
            updated_at: "2026-12-01T10:00:00Z",
          },
          items: [
            {
              seq: 1,
              question: "Ile kosztuje konto?",
              answer: "Nie wiem.",
              abstain: true,
              trace_id: null,
              created_at: "2026-12-01T10:00:01Z",
            },
          ],
        }}
      />,
    );
    expect(screen.getByText(/Ile kosztuje konto/)).toBeTruthy();
    expect(
      screen.getByRole("button", { name: /Odczytaj odpowiedź/i }),
    ).toBeTruthy();
  });
});

describe("ChatAnswerFeature operator panel", () => {
  it("keeps timing line after answer completes", () => {
    const answer: AnswerPayload = {
      text: "Odpowiedź testowa",
      abstain: false,
      timings_ms: { gemini_decisions: 8, ttft_ms: 120, total_ms: 500 },
    };
    render(
      <ChatAnswerFeature
        {...base}
        answer={answer}
        answerTimingsMs={{ bm25_knn: 40, rrf: 12 }}
        traceId="trace-1"
      />,
    );
    const line = screen.getAllByText(/Gemini 8ms/)[0]!;
    expect(line.textContent).toMatch(/TTFT 120ms/);
    expect(line.textContent).toMatch(/BM25\+kNN 40ms/);
  });

  it("exposes debug tury when operator panel is visible", () => {
    render(
      <ChatAnswerFeature
        {...base}
        answer={{ text: "x", abstain: false }}
        traceId="t-2"
        fragments={[
          {
            rank: 1,
            chunk_id: "c1",
            doc_id: "d1",
            title: "T",
            page: 1,
            text: "frag",
            score: 1,
            source: { label: "L" },
          },
        ]}
      />,
    );
    expect(screen.getByText("Debug tury")).toBeTruthy();
  });
});
