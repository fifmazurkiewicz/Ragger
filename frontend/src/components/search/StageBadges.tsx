import type { Stages } from "../../api/types";
import { DECISION_P_YES_THRESHOLD, buildStageBadges } from "./stageChips";

const VARIANT_CLASS: Record<
  ReturnType<typeof buildStageBadges>[number]["variant"],
  string
> = {
  default: "border-slate-200 bg-white text-slate-800",
  muted: "border-slate-100 bg-slate-50 text-slate-500",
  warn: "border-amber-200 bg-amber-50 text-amber-950",
};

export function StageBadges({
  stages,
  resultRank,
  compact = false,
}: {
  stages: Stages;
  resultRank?: number;
  /** Jedna linia w nagłówku karty wyniku. */
  compact?: boolean;
}) {
  const badges = buildStageBadges(stages);
  const decisionP = stages.gemini_decisions?.p_yes ?? null;
  const decisionRejected =
    decisionP != null && decisionP < DECISION_P_YES_THRESHOLD;

  return (
    <div
      className={
        compact ? "inline-flex flex-wrap items-center gap-1" : "mt-2 space-y-1"
      }
    >
      <ul
        className="flex flex-wrap gap-1.5"
        aria-label={
          resultRank != null
            ? `Etapy rankingu dla wyniku #${resultRank}`
            : "Etapy rankingu (debug)"
        }
      >
        {badges.map((badge) => (
          <li key={badge.key}>
            <span
              className={`inline-flex min-h-6 items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[11px] leading-tight ${VARIANT_CLASS[badge.variant]}`}
            >
              <span className="font-sans font-medium tracking-tight">
                {badge.label}
              </span>
              <span>{badge.detail}</span>
            </span>
          </li>
        ))}
      </ul>
      {decisionRejected && !compact ? (
        <p className="text-xs text-amber-800">
          odpadł na etapie decyzji: P(tak) {decisionP!.toFixed(2)} &lt;{" "}
          {DECISION_P_YES_THRESHOLD}
        </p>
      ) : null}
    </div>
  );
}
