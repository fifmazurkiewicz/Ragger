import type { BenchStageId } from "./benchReportTypes";
import type { SmokeReport, SmokeStageSnapshot } from "./smokeReportTypes";

const STAGES: BenchStageId[] = ["bm25", "knn", "rrf"];

export type SmokeCompareRow = {
  stage: string;
  metric: string;
  baseline: string;
  current: string;
  delta: string;
  regressed: boolean;
};

export type SmokeCompareSuccess = {
  ok: true;
  verdict: "PASS" | "REGRESSION";
  rows: SmokeCompareRow[];
  affected: string[];
};

export type SmokeCompareResult =
  SmokeCompareSuccess | { ok: false; error: string };

function snapshotMetrics(snapshot: SmokeStageSnapshot): Record<string, number> {
  const values: Record<string, number> = {};
  for (const [k, v] of Object.entries(snapshot.hit_at)) {
    values[`hit@${k}`] = v ? 1 : 0;
  }
  for (const [k, v] of Object.entries(snapshot.recall_at)) {
    values[`recall@${k}`] = v;
  }
  if (snapshot.mrr != null) values.mrr = snapshot.mrr;
  if (snapshot["ndcg@10"] != null) values["ndcg@10"] = snapshot["ndcg@10"];
  return values;
}

function validateSmokeReport(report: SmokeReport): string | null {
  if (report.golden_version !== "golden-smoke-1pct") {
    return "oczekiwany golden_version: golden-smoke-1pct";
  }
  if (
    report.case_count !== 1 ||
    report.evaluated_count !== 1 ||
    report.skipped_abstain !== 0
  ) {
    return "raport smoke musi mieć dokładnie jeden oceniony case";
  }
  if (!report.per_case[0] || Object.keys(report.metrics).length === 0) {
    return "niekompletny raport smoke";
  }
  return null;
}

function formatDelta(delta: number | null): string {
  if (delta == null) return "—";
  const sign = delta >= 0 ? "+" : "";
  return `${sign}${delta.toFixed(4)}`;
}

function metricLost(
  baseline: number | undefined,
  current: number | undefined,
  tolerance: number,
): boolean {
  if (baseline === undefined) return false;
  if (current === undefined) return true;
  return current - baseline < -tolerance;
}

export function compareSmokeReports(
  baseline: SmokeReport,
  current: SmokeReport,
  tolerance = 0,
): SmokeCompareResult {
  if (!Number.isFinite(tolerance) || tolerance < 0 || tolerance > 1) {
    return { ok: false, error: "tolerancja musi być z przedziału 0–1" };
  }
  for (const report of [baseline, current]) {
    const err = validateSmokeReport(report);
    if (err) return { ok: false, error: err };
  }
  if (baseline.config.top_k !== current.config.top_k) {
    return { ok: false, error: "nieporównywalne raporty: różne top_k" };
  }
  if (baseline.per_case[0]!.case_id !== current.per_case[0]!.case_id) {
    return { ok: false, error: "nieporównywalne raporty: różne case_id" };
  }

  const rows: SmokeCompareRow[] = [];
  const affected = new Set<string>();
  let regressed = false;
  const caseId = baseline.per_case[0]!.case_id;

  for (const stage of STAGES) {
    const oldMetrics = baseline.metrics[stage] ?? {};
    const newMetrics = current.metrics[stage] ?? {};
    const metrics = new Set([
      ...Object.keys(oldMetrics),
      ...Object.keys(newMetrics),
    ]);
    for (const metric of [...metrics].sort()) {
      const a = oldMetrics[metric];
      const b = newMetrics[metric];
      const delta = a != null && b != null ? b - a : (null as number | null);
      const lost = metricLost(a, b, tolerance);
      regressed ||= lost;
      if (lost) affected.add(`${caseId} · ${stage} · ${metric}`);
      rows.push({
        stage,
        metric,
        baseline: a != null ? String(a) : "—",
        current: b != null ? String(b) : "missing",
        delta: formatDelta(delta),
        regressed: lost,
      });
    }

    const oldCase = baseline.per_case[0]!.stages[stage];
    const newCase = current.per_case[0]!.stages[stage];
    if (oldCase) {
      const newValues = newCase ? snapshotMetrics(newCase) : {};
      for (const [metric, value] of Object.entries(snapshotMetrics(oldCase))) {
        const now = newValues[metric];
        const lost = metricLost(value, now, tolerance);
        if (lost) {
          regressed = true;
          affected.add(`${caseId} · ${stage} · ${metric}`);
        }
      }
    }
  }

  return {
    ok: true,
    verdict: regressed ? "REGRESSION" : "PASS",
    rows,
    affected: [...affected].sort(),
  };
}
