import type { AnswerPayload, Fragment } from "../../api/types";

/** Operator-facing turn snapshot for debug panel (no secrets). */
export function buildChatTurnDebugJson(input: {
  fragments: Fragment[];
  answer: AnswerPayload | null;
  answerStreamText: string;
  answerTimingsMs: Record<string, number>;
  answerDegraded: string[];
  traceId: string | null;
  answerRewrittenQuery: string | null;
  answerQueryClass: string;
}): object {
  const {
    fragments,
    answer,
    answerStreamText,
    answerTimingsMs,
    answerDegraded,
    traceId,
    answerRewrittenQuery,
    answerQueryClass,
  } = input;
  return {
    trace_id: traceId,
    query_class: answerQueryClass,
    rewritten_query: answerRewrittenQuery,
    fragments_event: {
      timings_ms: answerTimingsMs,
      degraded: answerDegraded,
      count: fragments.length,
    },
    fragments: fragments.map((item) => ({
      rank: item.rank,
      chunk_id: item.chunk_id,
      score: item.score,
      stages: item.stages ?? null,
      source: { doc_id: item.doc_id, label: item.source.label },
    })),
    answer: answer
      ? {
          text: answer.text || answerStreamText,
          abstain: answer.abstain,
          stub: answer.stub ?? false,
          degraded: answer.degraded ?? [],
          timings_ms: answer.timings_ms ?? null,
          sources: answer.sources ?? [],
        }
      : answerStreamText
        ? { text: answerStreamText, streamed_only: true }
        : null,
  };
}
