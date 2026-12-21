import { describe, expect, it } from "vitest";
import {
  buildMockSearchResultPayload,
  buildMockSearchSseFrames,
  encodeSseBody,
} from "./searchMock";

describe("searchMock (OpenAPI shape)", () => {
  it("result payload has trace_id, results, timings_ms, degraded", () => {
    const payload = buildMockSearchResultPayload("bankomat", 5, "mock_test_id");
    const { _meta, ...body } = payload;
    void _meta;
    expect(body.trace_id).toBe("mock_test_id");
    expect(Array.isArray(body.results)).toBe(true);
    expect(body.results[0]).toMatchObject({
      chunk_id: expect.any(String),
      doc_id: expect.any(String),
      rank: expect.any(Number),
      source: expect.objectContaining({ label: expect.any(String) }),
      stages: expect.objectContaining({
        bm25: expect.any(Object),
        gemini_decisions: expect.objectContaining({
          p_yes: expect.any(Number),
        }),
      }),
    });
    expect(body.timings_ms).toMatchObject({
      bm25_knn: expect.any(Number),
      total: expect.any(Number),
    });
    expect(body.degraded).toEqual([]);
  });

  it("SSE frames end with result event", () => {
    const frames = buildMockSearchSseFrames("test", 3, "mock_abc");
    expect(frames.at(-1)?.event).toBe("result");
    const body = encodeSseBody(frames);
    expect(body).toContain("event: stage");
    expect(body).toContain("event: result");
  });
});
