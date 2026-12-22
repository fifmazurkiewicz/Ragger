import type { Stages } from "../../api/types";
import { DECISION_P_YES_THRESHOLD } from "./funnelUtils";

export { DECISION_P_YES_THRESHOLD };

export type StageBadgeKey = "bm25" | "knn" | "rrf" | "decision" | "cohere";

export type StageBadge = {
  key: StageBadgeKey;
  label: string;
  detail: string;
  variant: "default" | "muted" | "warn";
};

function posDetail(pos?: { rank: number | null; score: number | null }) {
  if (!pos || pos.rank == null) return "—";
  const score =
    pos.score != null ? ` (${pos.score.toFixed(pos.score < 1 ? 3 : 1)})` : "";
  return `#${pos.rank}${score}`;
}

export function buildStageBadges(stages: Stages): StageBadge[] {
  const badges: StageBadge[] = [
    {
      key: "bm25",
      label: "BM25",
      detail: posDetail(stages.bm25),
      variant: stages.bm25?.rank == null ? "muted" : "default",
    },
    {
      key: "knn",
      label: "kNN",
      detail: posDetail(stages.knn),
      variant: stages.knn?.rank == null ? "muted" : "default",
    },
    {
      key: "rrf",
      label: "RRF",
      detail: posDetail(stages.rrf),
      variant: stages.rrf?.rank == null ? "muted" : "default",
    },
  ];
  const decision = stages.gemini_decisions;
  if (decision?.p_yes != null) {
    const low = decision.p_yes < DECISION_P_YES_THRESHOLD;
    badges.push({
      key: "decision",
      label: "Decyzja",
      detail: `P(tak) ${decision.p_yes.toFixed(2)}`,
      variant: low ? "warn" : "default",
    });
  }
  if (stages.rerank) {
    badges.push({
      key: "cohere",
      label: "Cohere",
      detail: posDetail(stages.rerank),
      variant: stages.rerank.rank == null ? "muted" : "default",
    });
  }
  return badges;
}

export function formatStageChips(stages: Stages): string[] {
  return buildStageBadges(stages).map((badge) => {
    if (badge.key === "decision") return badge.detail;
    if (badge.detail === "—") return `${badge.label} —`;
    return `${badge.label} ${badge.detail}`;
  });
}

export function decisionRejectedLabel(pYes: number): string {
  return `odpadł na etapie decyzji: P(tak) ${pYes.toFixed(2)} < ${DECISION_P_YES_THRESHOLD}`;
}
