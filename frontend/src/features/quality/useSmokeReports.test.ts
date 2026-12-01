import { afterEach, describe, expect, it, vi } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import * as qualityClient from "../../api/qualityClient";
import { useSmokeReports } from "./useSmokeReports";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("useSmokeReports", () => {
  it("refresh przełącza na raport z API", async () => {
    vi.spyOn(qualityClient, "fetchSmokeReports").mockResolvedValue([
      {
        run_id: "20261201T150000Z",
        golden_version: "golden-smoke-1pct",
        case_count: 1,
        evaluated_count: 1,
        skipped_abstain: 0,
        config: { top_k: 30 },
        metrics: {
          bm25: { "hit@1": 1 },
          knn: { "hit@1": 0 },
          rrf: { "hit@1": 1 },
        },
        per_case: [],
      },
    ]);

    const { result } = renderHook(() => useSmokeReports());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    result.current.refresh();

    await waitFor(() => {
      expect(result.current.source).toBe("api");
      expect(result.current.report?.run_id).toBe("20261201T150000Z");
    });
  });
});
