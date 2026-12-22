/**
 * Współdzielona logika mocka POST /v1/search (Vite dev + testy Vitest).
 * Pola wyniku zgodne z docs/api/search.openapi.yaml (SH-13).
 */

export const DEMO_CHUNKS = [
  {
    chunk_id: "chk_pko_04_a",
    page: 4,
    section: "Opłaty za wypłaty",
    text: "Wypłata gotówki z bankomatu za granicą — opłata 5 PLN plus prowizja 2% wartości wypłaty, minimum 10 PLN.",
    tokens: 28,
  },
  {
    chunk_id: "chk_pko_07_b",
    page: 7,
    section: "Konto za zero",
    text: "Konto za zero nie wymaga minimalnej kwoty wpływu. Opłata miesięczna 0 PLN przy spełnieniu warunków aktywności.",
    tokens: 32,
  },
  {
    chunk_id: "chk_pko_12_c",
    page: 12,
    section: "Karty debetowe",
    text: "Karta debetowa wydawana jest bez opłaty rocznej w pierwszym roku; kolejne lata — 25 PLN przy braku transakcji.",
    tokens: 30,
  },
] as const;

export const MOCK_DECISION_REJECTED = [
  {
    chunk_id: "chk_pko_09_rej",
    source: { label: "TOiP PKO BP, s. 9" },
    page: 9,
    p_yes: 0.41,
  },
] as const;

export type MockSearchRequest = {
  query?: string;
  top_k?: number;
};

export type MockSseFrame = { event: string; data: unknown };

export function mockSearchResults(query: string) {
  const q = query.toLowerCase();
  const hits = DEMO_CHUNKS.filter((chunk) =>
    q
      .split(/\s+/)
      .some(
        (word) => word.length > 2 && chunk.text.toLowerCase().includes(word),
      ),
  );
  const ordered = hits.length > 0 ? hits : DEMO_CHUNKS.slice(0, 2);
  const docId = "00000000-0000-0000-0000-000000000099";

  return ordered.map((chunk, index) => {
    const bm25Rank = index + 1;
    const knnRank = index === 0 ? 2 : index === 1 ? 1 : index + 2;
    const rrfRank = index + 1;
    const cohereRank = index + 1;
    const pYes = index === 0 ? 0.97 : 0.88 - index * 0.05;
    return {
      rank: cohereRank,
      chunk_id: chunk.chunk_id,
      doc_id: docId,
      title: "TOiP PKO BP (mock)",
      page: chunk.page,
      section: chunk.section,
      text: chunk.text,
      score: 0.92 - index * 0.07,
      source: { label: `TOiP PKO BP, s. ${chunk.page}`, url: null },
      stages: {
        bm25: { rank: bm25Rank, score: 12.4 - index },
        knn: { rank: knnRank, score: 0.88 - index * 0.05 },
        rrf: { rank: rrfRank, score: 0.031 - index * 0.004 },
        gemini_decisions: { p_yes: pYes },
        rerank: { rank: cohereRank, score: 0.91 - index * 0.04 },
      },
    };
  });
}

export function buildMockSearchTrace(
  results: ReturnType<typeof mockSearchResults>,
) {
  return {
    bm25: results.map((r) => ({
      chunk_id: r.chunk_id,
      rank: r.stages.bm25.rank ?? 1,
      score: r.stages.bm25.score ?? 0,
    })),
    knn: results.map((r) => ({
      chunk_id: r.chunk_id,
      rank: r.stages.knn.rank ?? 1,
      score: r.stages.knn.score ?? 0,
    })),
    rrf: results.map((r) => ({
      chunk_id: r.chunk_id,
      rank: r.stages.rrf.rank ?? 1,
      score: r.stages.rrf.score ?? 0,
      bm25: r.stages.bm25,
      knn: r.stages.knn,
    })),
    gemini_decisions: results.map((r) => ({
      chunk_id: r.chunk_id,
      rank: r.stages.rrf.rank ?? 1,
      score: r.stages.rrf.score ?? 0,
      p_yes: r.stages.gemini_decisions?.p_yes ?? null,
    })),
    rerank: results.map((r) => ({
      chunk_id: r.chunk_id,
      rank: r.stages.rerank?.rank ?? 1,
      score: r.stages.rerank?.score ?? 0,
    })),
    rerank_skipped: false,
  };
}

export function buildMockSearchResultPayload(
  query: string,
  top_k: number,
  trace_id: string,
  options?: { debug?: boolean },
) {
  const degradedQuery = query.toLowerCase().includes("degraded");
  const results = mockSearchResults(query).slice(0, top_k);
  const trace = options?.debug ? buildMockSearchTrace(results) : undefined;
  return {
    trace_id,
    query_class: "retrieve" as const,
    rewritten_query: null,
    abstain: results.length === 0,
    message: null,
    degraded: degradedQuery ? (["rerank_skipped"] as const) : ([] as const),
    results,
    gemini_decisions_rejected: MOCK_DECISION_REJECTED,
    ...(trace ? { trace } : {}),
    timings_ms: {
      bm25_knn: 41,
      rrf: 3,
      gemini_decisions: 388,
      rerank: degradedQuery ? undefined : 210,
      total: degradedQuery ? 432 : 642,
    },
    _meta: {
      afterRrf: 30,
      afterDecision: 11,
      degradedQuery,
      resultCount: results.length,
    },
  };
}

export function buildMockSearchSseFrames(
  query: string,
  top_k: number,
  trace_id: string,
  options?: { debug?: boolean },
): MockSseFrame[] {
  const built = buildMockSearchResultPayload(query, top_k, trace_id, options);
  const { _meta, ...resultPayload } = built;
  const frames: MockSseFrame[] = [
    {
      event: "stage",
      data: {
        stage: "bm25_knn",
        elapsed_ms: 41,
        candidates: _meta.afterRrf,
        bm25_candidates: _meta.afterRrf,
        knn_candidates: _meta.afterRrf,
      },
    },
    {
      event: "stage",
      data: { stage: "rrf", elapsed_ms: 3, candidates: _meta.afterRrf },
    },
    {
      event: "stage",
      data: {
        stage: "gemini_decisions",
        elapsed_ms: 388,
        candidates: _meta.afterDecision,
      },
    },
  ];
  if (!_meta.degradedQuery) {
    frames.push({
      event: "stage",
      data: { stage: "rerank", elapsed_ms: 210, candidates: _meta.resultCount },
    });
  }
  frames.push({ event: "result", data: resultPayload });
  return frames;
}

export function encodeSseBody(frames: MockSseFrame[]): string {
  return frames
    .map(
      (frame) =>
        `event: ${frame.event}\ndata: ${JSON.stringify(frame.data)}\n\n`,
    )
    .join("");
}
