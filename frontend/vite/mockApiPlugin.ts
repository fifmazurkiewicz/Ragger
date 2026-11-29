import { randomUUID } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Plugin } from "vite";

const DEMO_CHUNKS = [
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
];

function readJsonBody(req: IncomingMessage): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on("data", (part) => chunks.push(part));
    req.on("end", () => {
      try {
        const raw = Buffer.concat(chunks).toString("utf8");
        resolve(raw ? JSON.parse(raw) : {});
      } catch (error) {
        reject(error);
      }
    });
    req.on("error", reject);
  });
}

function mockSearchResults(query: string) {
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
    return {
      rank: rrfRank,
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
      },
    };
  });
}

function writeSse(res: ServerResponse, event: string, payload: unknown): void {
  res.write(`event: ${event}\ndata: ${JSON.stringify(payload)}\n\n`);
}

/** Mock wyłącznie POST /v1/search (SSE); ingest proxuje do backendu. */
export function mockApiPlugin(): Plugin {
  return {
    name: "ragger-mock-search",
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const path = req.url?.split("?")[0] ?? "";
        if (req.method !== "POST" || path !== "/v1/search") {
          next();
          return;
        }

        try {
          const body = (await readJsonBody(req)) as {
            query?: string;
            top_k?: number;
          };
          const query = typeof body.query === "string" ? body.query : "";
          const top_k = typeof body.top_k === "number" ? body.top_k : 5;
          const results = mockSearchResults(query).slice(0, top_k);
          const trace_id = `mock_${randomUUID().slice(0, 12)}`;
          const payload = {
            trace_id,
            query_class: "retrieve" as const,
            rewritten_query: null,
            abstain: results.length === 0,
            message: null,
            degraded: [] as string[],
            results,
            timings_ms: { bm25_knn: 41, rrf: 8, total: 52 },
          };

          res.statusCode = 200;
          res.setHeader("Content-Type", "text/event-stream");
          res.setHeader("Cache-Control", "no-cache");
          res.setHeader("X-Mock", "1");
          writeSse(res, "stage", {
            stage: "bm25_knn",
            elapsed_ms: 41,
            candidates: 30,
          });
          writeSse(res, "stage", {
            stage: "rrf",
            elapsed_ms: 8,
            candidates: results.length,
          });
          writeSse(res, "result", payload);
          res.end();
        } catch {
          res.statusCode = 500;
          res.setHeader("Content-Type", "application/json");
          res.end(JSON.stringify({ error: "mock_error" }));
        }
      });
    },
  };
}
