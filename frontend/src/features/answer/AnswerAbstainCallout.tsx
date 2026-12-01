import {
  ANSWER_ABSTAIN_BADGE,
  ANSWER_ABSTAIN_CALLOUT,
  type AnswerAbstainKind,
} from "./answerAbstainPresentation";

export function AnswerAbstainBadge({ kind }: { kind: AnswerAbstainKind }) {
  if (kind === "none") return null;
  const label = ANSWER_ABSTAIN_BADGE[kind];
  const tone =
    kind === "clarify"
      ? "bg-sky-100 text-sky-900"
      : "bg-slate-200 text-slate-800";
  return (
    <span
      className={`rounded px-2 py-0.5 text-xs font-medium ${tone}`}
      aria-label={label}
    >
      {label}
    </span>
  );
}

export function AnswerAbstainCallout({ kind }: { kind: AnswerAbstainKind }) {
  if (kind === "none") return null;
  const callout = ANSWER_ABSTAIN_CALLOUT[kind];
  const tone =
    kind === "clarify"
      ? "border-sky-200 bg-sky-50 text-sky-950"
      : "border-slate-200 bg-white text-slate-800";
  return (
    <p
      className={`mt-2 rounded-lg border px-3 py-2 text-sm leading-snug ${tone}`}
      role="status"
    >
      {callout}
    </p>
  );
}
