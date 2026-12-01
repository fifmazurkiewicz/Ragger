import { QualityFeature } from "./QualityFeature";
import { useSmokeReports } from "./useSmokeReports";

export function QualityPage() {
  const smoke = useSmokeReports();

  return (
    <>
      <header className="mb-6 border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          Jakość · smoke bench
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          UI-06 (cienki): hit@k i QA-08 compare vs baseline lokalnie w
          przeglądarce.
        </p>
      </header>
      <QualityFeature
        report={smoke.report}
        baseline={smoke.baseline}
        currentSmoke={smoke.currentSmoke}
        onRefresh={smoke.refresh}
        refreshBusy={smoke.loading}
        refreshError={smoke.refreshError}
        reportSource={smoke.source}
        onRunSmoke={smoke.runSmoke}
        runSmokeBusy={smoke.runBusy}
        runSmokeError={smoke.runError}
        runSmokeSuccess={smoke.runSuccess}
      />
    </>
  );
}
