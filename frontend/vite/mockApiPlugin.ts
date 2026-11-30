import { randomUUID } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Plugin } from "vite";
import {
  buildMockSearchSseFrames,
  type MockSearchRequest,
} from "../src/api/mock/searchMock";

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

function writeSse(res: ServerResponse, event: string, payload: unknown): void {
  res.write(`event: ${event}\ndata: ${JSON.stringify(payload)}\n\n`);
}

/** Mock wyłącznie POST /v1/search (SSE); ingest proxuje do backendu. */
export function mockApiPlugin(): Plugin {
  return {
    name: "ragger-mock-search",
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const rawUrl = req.url ?? "";
        const path = rawUrl.split("?")[0] ?? "";
        if (req.method !== "POST" || path !== "/v1/search") {
          next();
          return;
        }

        try {
          const body = (await readJsonBody(req)) as MockSearchRequest;
          const query = typeof body.query === "string" ? body.query : "";
          const top_k = typeof body.top_k === "number" ? body.top_k : 5;
          const debug = rawUrl.includes("debug=true");
          const trace_id = `mock_${randomUUID().slice(0, 12)}`;
          const frames = buildMockSearchSseFrames(query, top_k, trace_id, {
            debug,
          });

          res.statusCode = 200;
          res.setHeader("Content-Type", "text/event-stream");
          res.setHeader("Cache-Control", "no-cache");
          res.setHeader("X-Mock", "1");
          for (const frame of frames) {
            writeSse(res, frame.event, frame.data);
          }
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
