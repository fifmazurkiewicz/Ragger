import type { BenchReport } from "./benchReportTypes";

export function pickLatestSmokeReport(
  reports: BenchReport[],
): BenchReport | null {
  const smoke = reports.filter(
    (report) => report.golden_version === "golden-smoke-1pct",
  );
  if (!smoke.length) return null;
  return [...smoke].sort((a, b) => b.run_id.localeCompare(a.run_id))[0]!;
}

export function loadBundledBenchReports(): BenchReport[] {
  const modules = import.meta.glob("../../../bench/reports/*.json", {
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
