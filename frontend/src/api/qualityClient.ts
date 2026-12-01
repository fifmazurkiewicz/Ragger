import type { SmokeReport } from "../features/quality/smokeReportTypes";
import { fetchJson } from "./http";

type SmokeReportList = { items: SmokeReport[] };

export type SmokeRunResponse = {
  run_id: string;
  report: SmokeReport;
};

export async function fetchSmokeReports(
  signal?: AbortSignal,
): Promise<SmokeReport[]> {
  const body = await fetchJson<SmokeReportList>(
    "/v1/admin/quality/smoke-reports",
    { signal },
  );
  return body.items;
}

export async function runSmoke1Pct(
  signal?: AbortSignal,
): Promise<SmokeRunResponse> {
  return fetchJson<SmokeRunResponse>("/v1/admin/quality/smoke-run", {
    method: "POST",
    signal,
  });
}
