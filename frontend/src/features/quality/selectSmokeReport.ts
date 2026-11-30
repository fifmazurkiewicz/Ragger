import type { BenchReport } from "./benchReportTypes";
import type { SmokeReport } from "./smokeReportTypes";

export function pickLatestSmokeReport(
  reports: BenchReport[],
): BenchReport | null {
  const smoke = reports.filter(
    (report) =>
      report.golden_version === "golden-smoke-1pct" &&
      report.run_id !== "qa08-baseline",
  );
  if (!smoke.length) return null;
  return [...smoke].sort((a, b) => b.run_id.localeCompare(a.run_id))[0]!;
}

export function loadBundledBenchReports(): BenchReport[] {
  const modules = import.meta.glob("../../../../bench/reports/*.json", {
    eager: true,
    import: "default",
  }) as Record<string, BenchReport>;
  return Object.values(modules).filter(
    (report) =>
      typeof report.run_id === "string" &&
      typeof report.golden_version === "string" &&
      report.metrics != null,
  );
}

export function loadBundledSmokeReports(): SmokeReport[] {
  const modules = import.meta.glob("../../../../bench/reports/*.json", {
    eager: true,
    import: "default",
  }) as Record<string, SmokeReport>;
  return Object.values(modules).filter(
    (report) => report.golden_version === "golden-smoke-1pct",
  );
}

export function pickQa08BaselineReport(
  reports: SmokeReport[],
): SmokeReport | null {
  return reports.find((report) => report.run_id === "qa08-baseline") ?? null;
}

export function pickLatestSmokeReportFull(
  reports: SmokeReport[],
): SmokeReport | null {
  const smoke = reports.filter(
    (report) =>
      report.golden_version === "golden-smoke-1pct" &&
      report.run_id !== "qa08-baseline",
  );
  if (!smoke.length) return null;
  return [...smoke].sort((a, b) => b.run_id.localeCompare(a.run_id))[0]!;
}
