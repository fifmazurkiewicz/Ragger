import type { IngestJobStatus } from "../../api/types";
import { ingestStepLabel } from "./ingestLabels";

const STEPS: IngestJobStatus["status"][] = [
  "queued",
  "parsing",
  "chunking",
  "indexing",
  "completed",
];

function stepIndex(status: IngestJobStatus["status"]): number {
  if (status === "failed") return -1;
  const idx = STEPS.indexOf(status);
  return idx >= 0 ? idx : 0;
}

export function IngestProgressSteps({
  status,
}: {
  status: IngestJobStatus["status"];
}) {
  const current = stepIndex(status);
  const failed = status === "failed";

  return (
    <ol
      className="mt-2 flex flex-wrap gap-1 text-[11px] text-slate-600"
      aria-label="Etapy ingestu"
    >
      {STEPS.map((step, index) => {
        const done = !failed && current > index;
        const active = !failed && current === index;
        return (
          <li
            key={step}
            className={`rounded px-1.5 py-0.5 ${
              active
                ? "bg-slate-900 font-medium text-white"
                : done
                  ? "bg-emerald-100 text-emerald-900"
                  : "bg-slate-100 text-slate-500"
            }`}
            aria-current={active ? "step" : undefined}
          >
            {ingestStepLabel(step)}
          </li>
        );
      })}
    </ol>
  );
}
