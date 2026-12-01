import type { SmokeReport } from "../features/quality/smokeReportTypes";
import { fetchJson } from "./http";

type SmokeReportList = { items: SmokeReport[] };

export async function fetchSmokeReports(
  signal?: AbortSignal,
): Promise<SmokeReport[]> {
  const body = await fetchJson<SmokeReportList>(
    "/v1/admin/quality/smoke-reports",
    { signal },
  );
  return body.items;
}
