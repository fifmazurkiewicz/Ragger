import type { Stages } from "../../api/types";
import { DREX_P_YES_THRESHOLD } from "./funnelUtils";

export { DREX_P_YES_THRESHOLD };

function posChip(name: string, pos?: { rank: number | null; score: number | null }) {
  if (!pos || pos.rank == null) return `${name} —`;
  const score =
    pos.score != null
      ? ` (${pos.score.toFixed(pos.score < 1 ? 3 : 1)})`
      : "";
  return `${name} #${pos.rank}${score}`;
}

export function formatStageChips(stages: Stages): string[] {
  const chips: string[] = [
    posChip("BM25", stages.bm25),
    posChip("kNN", stages.knn),
    posChip("RRF", stages.rrf),
  ];
  if (stages.drex?.p_yes != null) {
    chips.push(`P(tak) ${stages.drex.p_yes.toFixed(2)}`);
  }
  if (stages.rerank) {
    chips.push(posChip("Cohere", stages.rerank));
  }
  return chips;
}

export function drexRejectedLabel(pYes: number): string {
  return `odpadł na Drex: P(tak) ${pYes.toFixed(2)} < ${DREX_P_YES_THRESHOLD}`;
}