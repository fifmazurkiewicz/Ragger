import type { StageEvent } from "../../api/types";

export const DREX_P_YES_THRESHOLD = 0.75;
export const SEARCH_BUDGET_MS = 2000;

export type FunnelRow = {
  key: string;
  label: string;
  candidatesIn: number | null;
  candidatesOut: number | null;
  elapsedMs: number | null;
  skipped: boolean;
  skipLabel?: string;
};

export const STAGE_LABELS: Record<string, string> = {
  bm25: "BM25",
  knn: "kNN",
  rrf: "RRF",
  drex: "Drex Max",
  gemini_decisions: "Gemini decisions",
  rerank: "Cohere",
  router: "Router",
};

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
  return parts.join(", ");
}

export function buildFunnelRows(
  stageEvents: StageEvent[],
  timingsMs: Record<string, number>,
  degraded: string[],
): FunnelRow[] {
  const byStage = new Map(stageEvents.map((e) => [e.stage, e]));
  const bm25Knn = byStage.get("bm25_knn");
  const rrf = byStage.get("rrf");
  const drex = byStage.get("drex");
  const gemini = byStage.get("gemini_decisions");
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

  const pool = bm25Knn?.candidates ?? rrf?.candidates ?? null;
  const bm25Ms = timingsMs.bm25_knn ?? bm25Knn?.elapsed_ms ?? null;

  push({
    key: "bm25",
    label: STAGE_LABELS.bm25,
    candidatesIn: null,
    candidatesOut: pool,
    elapsedMs: bm25Ms,
    skipped: degraded.includes("embedding_unavailable"),
    skipLabel: degraded.includes("embedding_unavailable")
      ? "bez kNN (embedding_unavailable)"
      : undefined,
  });

  push({
    key: "knn",
    label: STAGE_LABELS.knn,
    candidatesIn: pool,
    candidatesOut: pool,
    elapsedMs: degraded.includes("embedding_unavailable") ? null : bm25Ms,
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

  const drexSkipped = degraded.includes("drex_skipped");
  const drexVisible = drexSkipped || drex != null || timingsMs.drex != null;
  if (drexVisible) {
    push({
      key: "drex",
      label: STAGE_LABELS.drex,
      candidatesIn: afterRrf,
      candidatesOut: drexSkipped ? null : (drex?.candidates ?? afterRrf),
      elapsedMs: drexSkipped
        ? null
        : (timingsMs.drex ?? drex?.elapsed_ms ?? null),
      skipped: drexSkipped,
      skipLabel: drexSkipped ? "pominięto: drex_skipped" : undefined,
    });
  }

  const geminiSkipped = degraded.includes("gemini_decisions_skipped");
  const geminiVisible =
    geminiSkipped ||
    gemini != null ||
    timingsMs.gemini_decisions != null;
  if (geminiVisible) {
    push({
      key: "gemini_decisions",
      label: STAGE_LABELS.gemini_decisions,
      candidatesIn: afterRrf,
      candidatesOut: geminiSkipped
        ? null
        : (gemini?.candidates ?? afterRrf),
      elapsedMs: geminiSkipped
        ? null
        : (timingsMs.gemini_decisions ?? gemini?.elapsed_ms ?? null),
      skipped: geminiSkipped,
      skipLabel: geminiSkipped
        ? "pominięto: gemini_decisions_skipped"
        : undefined,
    });
  }

  const afterDrex = geminiVisible
    ? geminiSkipped
      ? afterRrf
      : (gemini?.candidates ?? afterRrf)
    : drexSkipped
      ? afterRrf
      : drexVisible
        ? (drex?.candidates ?? afterRrf)
        : afterRrf;
  const rerankSkipped = degraded.includes("rerank_skipped");
  const rerankVisible =
    rerankSkipped || rerank != null || timingsMs.rerank != null;
  if (rerankVisible) {
    push({
      key: "rerank",
      label: STAGE_LABELS.rerank,
      candidatesIn: afterDrex,
      candidatesOut: rerankSkipped ? null : (rerank?.candidates ?? afterDrex),
      elapsedMs: rerankSkipped
        ? null
        : (timingsMs.rerank ?? rerank?.elapsed_ms ?? null),
      skipped: rerankSkipped,
      skipLabel: rerankSkipped ? "pominięto: rerank_skipped" : undefined,
    });
  }

  return rows;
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
