import {
  ANSWER_ABSTAIN_BADGE,
  ANSWER_ABSTAIN_CALLOUT,
  ANSWER_DISAMBIGUATION_MIXED_CALLOUT,
  ANSWER_TRAILING_REFUSAL_CALLOUT,
  answerRefusalCallout,
  hasTrailingCanonicalRefusal,
  isDisambiguationMixedWithRates,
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

export function AnswerAbstainCallout({
  kind,
  fragmentCount = 0,
}: {
  kind: AnswerAbstainKind;
  fragmentCount?: number;
}) {
  if (kind === "none") return null;
  const callout =
    kind === "refusal"
      ? answerRefusalCallout(fragmentCount)
      : ANSWER_ABSTAIN_CALLOUT[kind];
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

export function AnswerDisambiguationMixedHint({
  answerText,
}: {
  answerText: string | null | undefined;
}) {
  const text = answerText?.trim() ?? "";
  if (!text || !isDisambiguationMixedWithRates(text)) return null;
  return (
    <p
      className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm leading-snug text-amber-950"
      role="status"
    >
      {ANSWER_DISAMBIGUATION_MIXED_CALLOUT}
    </p>
  );
}

export function AnswerTrailingRefusalHint({
  answerText,
  fragmentCount,
}: {
  answerText: string | null | undefined;
  fragmentCount: number;
}) {
  const text = answerText?.trim() ?? "";
  if (fragmentCount <= 0 || !text || !hasTrailingCanonicalRefusal(text)) {
    return null;
  }
  return (
    <p
      className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm leading-snug text-amber-950"
      role="status"
    >
      {ANSWER_TRAILING_REFUSAL_CALLOUT}
    </p>
  );
}
