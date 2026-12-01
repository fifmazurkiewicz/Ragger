import { useCallback, useEffect, useRef, useState } from "react";
import { HttpError } from "../../api/http";
import { fetchSmokeReports, runSmoke1Pct } from "../../api/qualityClient";
import type { BenchReport } from "./benchReportTypes";
import {
  loadBundledBenchReports,
  loadBundledSmokeReports,
  pickLatestSmokeReport,
  pickLatestSmokeReportFull,
  pickQa08BaselineReport,
} from "./selectSmokeReport";
import type { SmokeReport } from "./smokeReportTypes";

export type SmokeReportSource = "api" | "bundle";

export type UseSmokeReportsResult = {
  source: SmokeReportSource;
  report: BenchReport | null;
  baseline: SmokeReport | null;
  currentSmoke: SmokeReport | null;
  loading: boolean;
  refreshError: string | null;
  refresh: () => void;
  runBusy: boolean;
  runError: string | null;
  runSuccess: string | null;
  runSmoke: () => void;
};

const bundledBench = loadBundledBenchReports();
const bundledSmoke = loadBundledSmokeReports();

function fromReports(reports: SmokeReport[]): {
  report: BenchReport | null;
  baseline: SmokeReport | null;
  currentSmoke: SmokeReport | null;
} {
  return {
    report: pickLatestSmokeReport(reports as unknown as BenchReport[]),
    baseline: pickQa08BaselineReport(reports),
    currentSmoke: pickLatestSmokeReportFull(reports),
  };
}

export function useSmokeReports(): UseSmokeReportsResult {
  const bundleFallback = fromReports(bundledSmoke);
  const [source, setSource] = useState<SmokeReportSource>("bundle");
  const [report, setReport] = useState<BenchReport | null>(
    bundleFallback.report ?? pickLatestSmokeReport(bundledBench),
  );
  const [baseline, setBaseline] = useState<SmokeReport | null>(
    bundleFallback.baseline,
  );
  const [currentSmoke, setCurrentSmoke] = useState<SmokeReport | null>(
    bundleFallback.currentSmoke,
  );
  const [loading, setLoading] = useState(false);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [runBusy, setRunBusy] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [runSuccess, setRunSuccess] = useState<string | null>(null);
  const aliveRef = useRef(true);

  const apply = useCallback(
    (reports: SmokeReport[], nextSource: SmokeReportSource) => {
      const picked = fromReports(reports);
      setSource(nextSource);
      setReport(
        picked.report ??
          (nextSource === "bundle" ? pickLatestSmokeReport(bundledBench) : null),
      );
      setBaseline(picked.baseline);
      setCurrentSmoke(picked.currentSmoke);
    },
    [],
  );

  const load = useCallback(
    (manual: boolean) => {
      const controller = new AbortController();
      setLoading(true);
      if (manual) setRefreshError(null);
      fetchSmokeReports(controller.signal)
        .then((items) => {
          if (controller.signal.aborted || !aliveRef.current) return;
          if (items.length > 0) {
            apply(items, "api");
          } else if (manual) {
            apply(bundledSmoke, "bundle");
            setRefreshError(null);
          }
        })
        .catch((error: unknown) => {
          if (controller.signal.aborted || !aliveRef.current) return;
          apply(bundledSmoke, "bundle");
          if (error instanceof HttpError && error.status === 401) {
            setRefreshError(
              "Zaloguj się jako admin, aby odświeżyć raporty z dysku.",
            );
          } else if (manual) {
            setRefreshError(
              error instanceof Error
                ? error.message
                : "Nie udało się pobrać raportów.",
            );
          }
        })
        .finally(() => {
          if (!controller.signal.aborted && aliveRef.current) setLoading(false);
        });
      return () => controller.abort();
    },
    [apply],
  );

  useEffect(() => {
    aliveRef.current = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch
    const cancel = load(false);
    return () => {
      aliveRef.current = false;
      cancel();
    };
  }, [load]);

  const refresh = useCallback(() => {
    load(true);
  }, [load]);

  const runSmoke = useCallback(() => {
    const controller = new AbortController();
    setRunBusy(true);
    setRunError(null);
    setRunSuccess(null);
    runSmoke1Pct(controller.signal)
      .then((body) => {
        if (controller.signal.aborted || !aliveRef.current) return;
        apply([body.report], "api");
        setRunSuccess(`Run ${body.run_id} zapisany.`);
        setRefreshError(null);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted || !aliveRef.current) return;
        if (error instanceof HttpError && error.status === 401) {
          setRunError(
            "Zaloguj się jako admin (zakładka Admin), aby uruchomić smoke.",
          );
        } else if (error instanceof HttpError && error.status === 502) {
          const detail =
            typeof error.body?.detail === "string"
              ? error.body.detail
              : null;
          setRunError(detail ?? "Smoke nie powiódł się (502).");
        } else {
          setRunError(
            error instanceof Error ? error.message : "Smoke nie powiódł się.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted && aliveRef.current) setRunBusy(false);
      });
    return () => controller.abort();
  }, [apply]);

  return {
    source,
    report,
    baseline,
    currentSmoke,
    loading,
    refreshError,
    refresh,
    runBusy,
    runError,
    runSuccess,
    runSmoke,
  };
}