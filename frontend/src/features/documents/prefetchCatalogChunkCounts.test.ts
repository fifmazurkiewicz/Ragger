import { afterEach, describe, expect, it, vi } from "vitest";
import type { DocumentSummary } from "../../api/types";
import {
  PREFETCH_INGEST_CONCURRENCY,
  prefetchCatalogChunkCounts,
} from "./prefetchCatalogChunkCounts";

vi.mock("../../api/client", () => ({
  getDocumentIngest: vi.fn(),
}));

import { getDocumentIngest } from "../../api/client";

const mockedIngest = vi.mocked(getDocumentIngest);

function summary(docId: string): DocumentSummary {
  return {
    document: {
      doc_id: docId,
      filename: `${docId}.pdf`,
      title: docId,
      content_hash: "h",
      owner_id: "o",
      group_ids: [],
      storage_key: "k",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
    ingest_status: "completed",
    job_id: "j",
    title: docId,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  };
}

describe("prefetchCatalogChunkCounts", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("limits in-flight ingest fetches", async () => {
    expect(PREFETCH_INGEST_CONCURRENCY).toBeLessThanOrEqual(5);

    let inFlight = 0;
    let maxInFlight = 0;
    const ids = Array.from({ length: 12 }, (_, i) => `doc-${i}`);

    mockedIngest.mockImplementation(async (docId: string) => {
      inFlight += 1;
      maxInFlight = Math.max(maxInFlight, inFlight);
      await new Promise((r) => setTimeout(r, 5));
      inFlight -= 1;
      return {
        doc_id: docId,
        job_id: "j",
        status: "completed",
        trace: {
          steps: [
            {
              stage: "chunking",
              duration_ms: 1,
              metrics: { chunks: 1 },
              warnings: [],
            },
          ],
        },
      };
    });

    const counts: Record<string, number | null> = {};
    await prefetchCatalogChunkCounts(ids.map(summary), (id, n) => {
      counts[id] = n;
    });

    expect(mockedIngest).toHaveBeenCalledTimes(ids.length);
    expect(maxInFlight).toBeLessThanOrEqual(PREFETCH_INGEST_CONCURRENCY);
    expect(Object.keys(counts)).toHaveLength(ids.length);
  });
});
