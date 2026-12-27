import type { StageEvent } from "../../api/types";
import type {
  PipelineDecider,
  QueryPipelineSettings,
} from "../../features/search/queryPipelineSettings";

export const DECISION_P_YES_THRESHOLD = 0.75;
export const SEARCH_BUDGET_MS = 2000;

export type FunnelRow = {
  key: string;
  label: string;
  candidatesIn: number | null;
  candidatesOut: number | null;
  elapsedMs: number | null;
  skipped: boolean;
  skipLabel?: string;
  /** Soft-budget flag / retry info; shown also when the stage succeeded. */
  note?: string;
  /** Podmetryka etapu (np. pierwszy token); nie wchodzi do sumy. */
  detail?: string;
  /** Biegnie równolegle w bloku BM25 ‖ kNN; nie dodaje się do sumy. */
  parallel?: boolean;
};

export const STAGE_LABELS: Record<string, string> = {
  bm25: "BM25",
  knn: "kNN",
  rrf: "RRF",
  gemini_decisions: "Gemini decisions",
  rerank: "Cohere",
  rewrite: "Rewrite / klasyfikacja zapytania",
  embedding: "Embedding zapytania",
  agent: "Pętla agenta",
  other: "Inne / narzut",
  router: "Router",
};

export type DecisionFunnelContext = {
  decider: PipelineDecider;
};

export function decisionStageLabel(
  decider: PipelineDecider,
  event?: StageEvent | null,
): string {
  if (decider === "none") return "Etap decyzji";
  return event?.model ? `Gemini · ${event.model}` : "Gemini decisions";
}

export function formatCandidateFlow(
  candidatesIn: number | null,
  candidatesOut: number | null,
): string {
  if (candidatesIn == null && candidatesOut == null) return "—";
  if (candidatesIn != null && candidatesOut != null) {
    if (candidatesIn === candidatesOut) return String(candidatesOut);
    const dropped = candidatesIn - candidatesOut;
    if (dropped > 0) {
      return `${candidatesIn} → ${candidatesOut} (−${dropped})`;
    }
    return `${candidatesIn} → ${candidatesOut}`;
  }
  if (candidatesOut != null) return String(candidatesOut);
  return candidatesIn != null ? String(candidatesIn) : "—";
}

export function formatElapsed(ms: number | null): string {
  if (ms == null) return "—";
  return `${Math.round(ms)} ms`;
}

export function rowNarration(row: FunnelRow): string {
  const parts = [row.label];
  if (row.skipped && row.skipLabel) {
    parts.push(row.skipLabel);
    return parts.join(": ");
  }
  const flow = formatCandidateFlow(row.candidatesIn, row.candidatesOut);
  if (flow !== "—") parts.push(flow + " kandydatów");
  const time = formatElapsed(row.elapsedMs);
  if (time !== "—") parts.push(time);
  if (row.detail) parts.push(row.detail);
  if (row.note) parts.push(row.note);
  return parts.join(", ");
}

export const DECISION_SOFT_BUDGET_S = 5;

function decisionNote(event: StageEvent | undefined): string | undefined {
  const parts: string[] = [];
  if (event?.threshold != null && event.status !== "disabled") {
    parts.push(`próg P(tak) ≥ ${event.threshold}`);
  }
  if (event?.soft_budget_exceeded) {
    parts.push(`przekroczono miękki budżet ${DECISION_SOFT_BUDGET_S} s`);
  }
  if (event?.retry_after_s != null && event.retry_after_s > 0) {
    parts.push(
      `limit dostawcy, ponowiono po ${Math.round(event.retry_after_s * 10) / 10} s`,
    );
  }
  return parts.length > 0 ? parts.join("; ") : undefined;
}

function decisionSkipLabel(
  event: StageEvent | undefined,
  degraded: string[],
  decider: PipelineDecider,
): string | undefined {
  if (event?.reason) return event.reason;
  if (event?.status === "disabled" || decider === "none") {
    return "wyłączony w ustawieniach";
  }
  if (event?.status === "timeout") return "przekroczony budżet";
  if (event?.status === "error") return "błąd dostawcy";
  if (degraded.includes("gemini_decisions_skipped")) {
    return "błąd dostawcy";
  }
  return undefined;
}

export function buildFunnelRows(
  stageEvents: StageEvent[],
  timingsMs: Record<string, number>,
  degraded: string[],
  decision?: DecisionFunnelContext | null,
): FunnelRow[] {
  const byStage = new Map(stageEvents.map((e) => [e.stage, e]));
  const bm25Knn = byStage.get("bm25_knn");
  const rrf = byStage.get("rrf");
  const rerank = byStage.get("rerank");
  const router = byStage.get("router");

  const rows: FunnelRow[] = [];
  const push = (row: FunnelRow) => rows.push(row);

  if (router) {
    push({
      key: "router",
      label: STAGE_LABELS.router,
      candidatesIn: null,
      candidatesOut: router.candidates,
      elapsedMs: timingsMs.router ?? router.elapsed_ms,
      skipped: false,
    });
  }

  if (timingsMs.rewrite != null) {
    push({
      key: "rewrite",
      label: STAGE_LABELS.rewrite,
      candidatesIn: null,
      candidatesOut: null,
      elapsedMs: timingsMs.rewrite,
      skipped: false,
      detail:
        timingsMs.rewrite_ttft != null
          ? `pierwszy token: ${formatElapsed(timingsMs.rewrite_ttft)}`
          : undefined,
    });
  }

  // `candidates` = unia BM25∪kNN; osobne liczby list (D-129) gdy backend je wyśle.
  const pool = bm25Knn?.candidates ?? rrf?.candidates ?? null;
  const bm25Out = bm25Knn?.bm25_candidates ?? null;
  const knnOut = bm25Knn?.knn_candidates ?? null;
  const blockMs = timingsMs.bm25_knn ?? bm25Knn?.elapsed_ms ?? null;
  // Rozbicie bloku (tylko debug): BM25 ‖ (embedding → kNN). Bez niego oba
  // wiersze pokazują czas całego bloku, jak dotąd.
  const split = timingsMs.bm25 != null && timingsMs.knn != null;
  const bm25Ms = split ? timingsMs.bm25 : blockMs;
  const knnMs = split ? timingsMs.knn : blockMs;

  push({
    key: "bm25",
    label: STAGE_LABELS.bm25,
    candidatesIn: null,
    candidatesOut: bm25Out ?? pool,
    elapsedMs: bm25Ms,
    skipped: false,
    parallel: split,
  });

  if (split && timingsMs.embedding != null) {
    push({
      key: "embedding",
      label: STAGE_LABELS.embedding,
      candidatesIn: null,
      candidatesOut: null,
      elapsedMs: timingsMs.embedding,
      skipped: false,
      parallel: true,
    });
  }

  push({
    key: "knn",
    label: STAGE_LABELS.knn,
    candidatesIn: null,
    candidatesOut:
      knnOut ?? (degraded.includes("embedding_unavailable") ? 0 : pool),
    elapsedMs: degraded.includes("embedding_unavailable") ? null : knnMs,
    parallel: split,
    skipped: degraded.includes("embedding_unavailable"),
    skipLabel: degraded.includes("embedding_unavailable")
      ? "pominięto (embedding_unavailable)"
      : undefined,
  });

  const afterRrf = rrf?.candidates ?? pool;
  push({
    key: "rrf",
    label: STAGE_LABELS.rrf,
    candidatesIn: pool,
    candidatesOut: afterRrf,
    elapsedMs: timingsMs.rrf ?? rrf?.elapsed_ms ?? null,
    skipped: false,
  });

  const decisionEvent = byStage.get("gemini_decisions");
  const decider: PipelineDecider =
    decision?.decider ??
    (decisionEvent?.status === "disabled" ? "none" : "gemini_decisions");
  const decisionSkipped =
    decider === "none" ||
    decisionEvent?.status === "disabled" ||
    decisionEvent?.status === "error" ||
    decisionEvent?.status === "timeout" ||
    decisionEvent?.status === "skipped" ||
    degraded.includes("gemini_decisions_skipped");
  const skipLabel = decisionSkipLabel(decisionEvent, degraded, decider);
  const decisionOut = decisionSkipped
    ? null
    : (decisionEvent?.candidates ?? afterRrf);
  const decisionMs = decisionSkipped
    ? decisionEvent?.status === "timeout" || decisionEvent?.status === "error"
      ? (timingsMs.gemini_decisions ?? decisionEvent?.elapsed_ms ?? null)
      : null
    : (timingsMs.gemini_decisions ?? decisionEvent?.elapsed_ms ?? null);

  push({
    key: "gemini_decisions",
    label: decisionStageLabel(decider, decisionEvent),
    candidatesIn: afterRrf,
    candidatesOut: decisionOut,
    elapsedMs: decisionMs,
    skipped: decisionSkipped,
    skipLabel,
    note: decisionNote(decisionEvent),
  });

  const afterDecision = decisionSkipped
    ? afterRrf
    : (decisionEvent?.candidates ?? afterRrf);
  const rerankSkipped = degraded.includes("rerank_skipped");
  const rerankVisible =
    rerankSkipped || rerank != null || timingsMs.rerank != null;
  if (rerankVisible) {
    push({
      key: "rerank",
      label: STAGE_LABELS.rerank,
      candidatesIn: afterDecision,
      candidatesOut: rerankSkipped
        ? null
        : (rerank?.candidates ?? afterDecision),
      elapsedMs: rerankSkipped
        ? null
        : (timingsMs.rerank ?? rerank?.elapsed_ms ?? null),
      skipped: rerankSkipped,
      skipLabel: rerankSkipped ? "pominięto: rerank_skipped" : undefined,
    });
  }

  if (timingsMs.agent != null) {
    push({
      key: "agent",
      label: STAGE_LABELS.agent,
      candidatesIn: null,
      candidatesOut: null,
      elapsedMs: timingsMs.agent,
      skipped: false,
    });
  }
  if (timingsMs.other != null && timingsMs.other >= 1) {
    push({
      key: "other",
      label: STAGE_LABELS.other,
      candidatesIn: null,
      candidatesOut: null,
      elapsedMs: timingsMs.other,
      skipped: false,
    });
  }

  return rows;
}

/**
 * Suma wierszy bez równoległych (BM25/embedding/kNN) plus blok BM25 ‖ kNN
 * (`bm25_knn`); ma się równać `timings.total` (±zaokrąglenie).
 */
export function funnelRowsSumMs(
  rows: FunnelRow[],
  timingsMs: Record<string, number>,
): number {
  const sequential = rows
    .filter((r) => !r.parallel && r.key !== "bm25" && r.key !== "knn")
    .reduce((acc, r) => acc + (r.elapsedMs ?? 0), 0);
  return sequential + (timingsMs.bm25_knn ?? 0);
}

/** Distinct stage outs for header, e.g. `82→30→18→5`. */
export function funnelCandidateChain(rows: FunnelRow[]): string | null {
  const counts: number[] = [];
  for (const row of rows) {
    if (row.key === "router" || row.skipped || row.candidatesOut == null) {
      continue;
    }
    if (counts.length > 0 && counts[counts.length - 1] === row.candidatesOut) {
      continue;
    }
    counts.push(row.candidatesOut);
  }
  if (counts.length === 0) return null;
  return counts.join("→");
}

export function formatFunnelDuration(totalMs: number): string {
  if (totalMs >= 1000) {
    const seconds = totalMs / 1000;
    const digits = seconds >= 10 ? 1 : 1;
    return `${seconds.toFixed(digits).replace(".", ",")} s`;
  }
  return `${Math.round(totalMs)} ms`;
}

export function funnelSummaryLine(
  rows: FunnelRow[],
  totalMs: number | null,
  degraded: string[],
  degradedLabels: Record<string, string>,
): string {
  const parts: string[] = ["Jak to znaleziono"];
  const chain = funnelCandidateChain(rows);
  if (chain) parts.push(chain);
  if (totalMs != null) {
    parts.push(formatFunnelDuration(totalMs));
    if (totalMs > SEARCH_BUDGET_MS) parts.push("przekroczono budżet");
  }
  if (degraded.length > 0) {
    const labels = degraded.map((d) => degradedLabels[d] ?? d).join(", ");
    parts.push(`tryb awaryjny (${labels})`);
  }
  return parts.join(" · ");
}

export function decisionContextFromSettings(
  settings: QueryPipelineSettings,
): DecisionFunnelContext {
  return {
    decider: settings.decider,
  };
}

/** Banner detail: why a decision stage fell back, e.g. "Gemini decisions pominięty: …". */
export function decisionSkipNotes(events: StageEvent[]): string[] {
  return events
    .filter(
      (e) =>
        e.stage === "gemini_decisions" &&
        (e.status === "error" || e.status === "timeout") &&
        Boolean(e.reason),
    )
    .map((e) => `Gemini decisions pominięty: ${e.reason}`);
}
