import { randomUUID } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Plugin } from "vite";

type JobRecord = {
  job_id: string;
  doc_id: string;
  filename: string;
  createdAt: number;
};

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

function sendJson(res: ServerResponse, status: number, body: unknown) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json");
  res.end(JSON.stringify(body));
}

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

function drainBody(req: IncomingMessage): Promise<void> {
  return new Promise((resolve, reject) => {
    req.on("data", () => {});
    req.on("end", () => resolve());
    req.on("error", reject);
  });
}

function jobPhase(job: JobRecord): {
  status: "queued" | "processing" | "completed";
  progress: number;
  step: string;
} {
  const elapsed = Date.now() - job.createdAt;
  if (elapsed < 1200) {
    return { status: "queued", progress: 0, step: "Kolejka" };
  }
  if (elapsed < 4500) {
    const progress = Math.min(85, Math.floor((elapsed - 1200) / 40));
    return {
      status: "processing",
      progress,
      step: "Docling → chunki → Qdrant",
    };
  }
  return { status: "completed", progress: 100, step: "Gotowe" };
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
  const docId = "doc_mock_pko";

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

export function mockApiPlugin(): Plugin {
  const jobs = new Map<string, JobRecord>();
  const docTitles = new Map<string, string>();

  return {
    name: "ragger-mock-api",
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const path = req.url?.split("?")[0] ?? "";
        if (!path.startsWith("/v1")) {
          next();
          return;
        }

        try {
          if (req.method === "POST" && path === "/v1/documents") {
            await drainBody(req);
            const filename = `dokument-${jobs.size + 1}.pdf`;
            const doc_id = `doc_${randomUUID().slice(0, 8)}`;
            const job_id = `job_${randomUUID().slice(0, 8)}`;
            const batch_id = `bat_${randomUUID().slice(0, 8)}`;
            docTitles.set(doc_id, filename);
            jobs.set(job_id, {
              job_id,
              doc_id,
              filename,
              createdAt: Date.now(),
            });
            sendJson(res, 202, {
              batch_id,
              items: [
                {
                  filename,
                  doc_id,
                  version: 1,
                  status: "queued",
                  job_id,
                },
              ],
            });
            return;
          }

          if (req.method === "GET" && path.startsWith("/v1/jobs/")) {
            const job_id = path.slice("/v1/jobs/".length);
            const job = jobs.get(job_id);
            if (!job) {
              sendJson(res, 404, { error: "job_not_found", detail: job_id });
              return;
            }
            const phase = jobPhase(job);
            sendJson(res, 200, {
              job_id,
              doc_id: job.doc_id,
              filename: job.filename,
              status: phase.status,
              progress: phase.progress,
              step: phase.step,
            });
            return;
          }

          if (req.method === "GET" && path.endsWith("/chunks")) {
            const match = /^\/v1\/documents\/([^/]+)\/chunks$/.exec(path);
            if (!match) {
              next();
              return;
            }
            const doc_id = decodeURIComponent(match[1]);
            sendJson(res, 200, {
              doc_id,
              title: docTitles.get(doc_id) ?? "TOiP PKO BP (mock)",
              chunks: DEMO_CHUNKS,
            });
            return;
          }

          if (req.method === "POST" && path === "/v1/search") {
            const body = (await readJsonBody(req)) as {
              query?: string;
              top_k?: number;
            };
            const query = typeof body.query === "string" ? body.query : "";
            const top_k = typeof body.top_k === "number" ? body.top_k : 5;
            const results = mockSearchResults(query).slice(0, top_k);
            sendJson(res, 200, {
              trace_id: `tr_${randomUUID().slice(0, 12)}`,
              query_class: "retrieve",
              rewritten_query: query,
              abstain: false,
              message: null,
              degraded: [],
              results,
              timings_ms: { bm25_knn: 41, rrf: 8, total: 52 },
            });
            return;
          }

          sendJson(res, 501, {
            error: "mock_not_implemented",
            detail: `${req.method} ${path}`,
          });
        } catch {
          sendJson(res, 500, { error: "mock_error" });
        }
      });
    },
  };
}
