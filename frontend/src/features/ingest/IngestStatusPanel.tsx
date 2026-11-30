import type { IngestJobStatus } from "../../api/types";
import {
  ingestErrorLabel,
  ingestProgress,
  ingestQueueHint,
  ingestStepLabel,
  TERMINAL_JOB,
} from "./ingestLabels";
import { IngestProgressSteps } from "./IngestProgressSteps";
import { ingestJobWarnings } from "./ingestJobWarnings";

export function IngestStatusPanel({
  filename,
  status,
  selected,
  streamError,
  connectingHint,
  onSelect,
  onCancel,
  cancelBusy,
}: {
  filename: string;
  status: IngestJobStatus | null;
  selected: boolean;
  streamError?: string | null;
  connectingHint?: string | null;
  onSelect: () => void;
  onCancel?: () => void;
  cancelBusy?: boolean;
}) {
  const progress = status ? ingestProgress(status.status) : 0;
  const failed = status?.status === "failed";
  const completed = status?.status === "completed";
  const traceWarnings = status ? ingestJobWarnings(status.trace) : [];

  return (
    <div
      className={`rounded-lg border p-3 ${
        selected ? "border-slate-400 bg-slate-50" : "border-slate-100"
      }`}
    >
      <div aria-live="polite" className="space-y-2">
        <p className="text-sm font-medium text-slate-800">{filename}</p>
        {status ? (
          <>
            <p className="text-xs text-slate-500 font-mono">{status.job_id}</p>
            <div
              className="h-2 overflow-hidden rounded-full bg-slate-100"
              role="progressbar"
              aria-label={`Postęp: ${filename}`}
              aria-valuenow={progress}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className={`h-full rounded-full motion-reduce:transition-none transition-[width] duration-300 ${
                  failed ? "bg-red-600" : "bg-emerald-600"
                }`}
                style={{ width: `${progress}%` }}
              />
            </div>
            <IngestProgressSteps status={status.status} />
            <p className="text-xs text-slate-500" role="status">
              {status.status} · {ingestStepLabel(status.status)}
              {status.status !== "failed"
                ? ` · ${status.chunks_count} chunków`
                : null}
            </p>
            {ingestQueueHint(status) ? (
              <p className="text-xs text-slate-600" role="status">
                {ingestQueueHint(status)}
              </p>
            ) : null}
            {status.cancel_requested && !TERMINAL_JOB.has(status.status) ? (
              <p className="text-xs text-amber-800" role="status">
                Anulowanie…
              </p>
            ) : null}
            {failed && status.error_code ? (
              <p role="alert" className="text-xs text-red-700">
                {ingestErrorLabel(status.error_code)}
              </p>
            ) : null}
            {traceWarnings.length > 0 ? (
              <ul
                className="list-disc pl-5 text-xs text-amber-900"
                aria-label="Ostrzeżenia ingestu"
              >
                {traceWarnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            ) : null}
          </>
        ) : (
          <p className="text-xs text-slate-500" role="status">
            {connectingHint ?? "Łączenie SSE…"}
          </p>
        )}
        {streamError ? (
          <p role="alert" className="text-xs text-red-700">
            {streamError}
          </p>
        ) : null}
      </div>
      {status && !TERMINAL_JOB.has(status.status) && onCancel ? (
        <button
          type="button"
          disabled={cancelBusy || status.cancel_requested === true}
          onClick={onCancel}
          className="mt-3 min-h-11 w-full rounded-lg border border-red-200 bg-white px-3 text-sm font-medium text-red-900 hover:bg-red-50 disabled:opacity-50"
        >
          {cancelBusy || status.cancel_requested
            ? "Anulowanie…"
            : "Anuluj ingest"}
        </button>
      ) : null}
      {completed ? (
        <button
          type="button"
          onClick={onSelect}
          className="mt-3 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-left text-sm font-medium hover:bg-slate-50"
        >
          Pokaż chunki
        </button>
      ) : null}
    </div>
  );
}
