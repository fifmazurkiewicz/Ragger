import { formatAnswerDegradedNote } from "./answerVoiceLabels";

/** Operator timings from search `fragments` + answer generation (`timings_ms`). */

const ORDERED_KEYS = [
  "drex",
  "gemini_decisions",
  "bm25_knn",
  "rrf",
  "rerank",
  "ttft_ms",
  "ttlt_ms",
  "total_ms",
  "total",
] as const;

const LABELS: Record<string, string> = {
  drex: "Drex",
  gemini_decisions: "Gemini",
  bm25_knn: "BM25+kNN",
  rrf: "RRF",
  rerank: "rerank",
  ttft_ms: "TTFT",
  ttlt_ms: "TTLT",
  total_ms: "total",
  total: "total",
};

function formatMs(ms: number): string {
  if (!Number.isFinite(ms)) return "—";
  if (ms >= 1000) {
    const seconds = ms / 1000;
    const digits = seconds >= 10 ? 1 : 2;
    return `${seconds.toFixed(digits)}s`;
  }
  return `${Math.round(ms)}ms`;
}

function orderedEntries(
  timings: Record<string, number>,
): Array<[string, number]> {
  const used = new Set<string>();
  const ordered: Array<[string, number]> = [];
  for (const key of ORDERED_KEYS) {
    const value = timings[key];
    if (typeof value === "number") {
      ordered.push([key, value]);
      used.add(key);
    }
  }
  // Prefer total_ms over search `total` when both exist.
  if (used.has("total_ms") && used.has("total")) {
    return ordered.filter(([key]) => key !== "total");
  }
  for (const [key, value] of Object.entries(timings)) {
    if (used.has(key) || typeof value !== "number") continue;
    ordered.push([key, value]);
  }
  return ordered;
}

function timingLabel(key: string, degraded: string[]): string {
  if (key === "drex" && degraded.includes("drex_skipped")) {
    return "Drex skip/timeout";
  }
  if (
    key === "gemini_decisions" &&
    degraded.includes("gemini_decisions_skipped")
  ) {
    return "Gemini skip/timeout";
  }
  if (key === "rerank" && degraded.includes("rerank_skipped")) {
    return "rerank skip";
  }
  return LABELS[key] ?? key;
}

export function AnswerTurnTimings({
  timings,
  degraded,
  compact = false,
}: {
  timings: Record<string, number>;
  degraded: string[];
  /** Jedna linia w nagłówku zwijanej sekcji. */
  compact?: boolean;
}) {
  const entries = orderedEntries(timings);
  const degradedNote = formatAnswerDegradedNote(degraded);
  if (entries.length === 0 && !degradedNote) return null;
  const line = entries
    .map(([key, ms]) => `${timingLabel(key, degraded)} ${formatMs(ms)}`)
    .join(" · ");
  if (compact) {
    return (
      <span
        className="font-mono text-xs font-normal text-slate-600"
        role="status"
      >
        {[line, degradedNote ? `degradacja: ${degradedNote}` : null]
          .filter(Boolean)
          .join(" · ")}
      </span>
    );
  }
  return (
    <div className="mt-2 space-y-1 text-xs text-slate-600">
      {line ? (
        <p className="font-mono" role="status">
          {line}
        </p>
      ) : null}
      {degradedNote ? (
        <p className="text-amber-800" role="status">
          Degradacja: {degradedNote}
        </p>
      ) : null}
    </div>
  );
}
