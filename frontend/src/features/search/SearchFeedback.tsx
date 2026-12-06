import type { SearchFeedbackVote } from "./searchFeedbackStorage";

export function SearchFeedback({
  traceId,
  vote,
  disabled,
  onVote,
  embed = false,
}: {
  traceId: string;
  vote: SearchFeedbackVote | null;
  disabled: boolean;
  onVote: (vote: SearchFeedbackVote) => void;
  /** Bez zewnętrznej ramki — wewnątrz SearchEvaluationPanel (kciuki w summary). */
  embed?: boolean;
}) {
  const groupId = "search-feedback";

  const body = (
    <>
      <p id={`${groupId}-label`} className="text-sm font-medium text-slate-800">
        Ocena wyników (lokalnie)
      </p>
      <p className="mt-1 text-xs text-slate-600">
        UI-05 · zapis w przeglądarce powiązany z{" "}
        <code className="text-[11px]">trace_id</code>.
      </p>
      {embed ? null : (
        <div className="mt-2 flex flex-wrap gap-2">
          <FeedbackButton
            vote="up"
            label="Przydatne"
            emoji="👍"
            active={vote === "up"}
            disabled={disabled}
            onPress={() => onVote("up")}
          />
          <FeedbackButton
            vote="down"
            label="Nieprzydatne"
            emoji="👎"
            active={vote === "down"}
            disabled={disabled}
            onPress={() => onVote("down")}
          />
        </div>
      )}
      {vote ? (
        <p className="mt-2 text-xs text-slate-600" role="status">
          Zapisano {vote === "up" ? "👍" : "👎"} dla trace{" "}
          <span className="font-mono">{traceId}</span>.
        </p>
      ) : null}
    </>
  );

  if (embed) {
    return (
      <div role="group" aria-labelledby={`${groupId}-label`}>
        {body}
      </div>
    );
  }

  return (
    <div
      className="mt-4 rounded-lg border border-slate-100 bg-slate-50 p-3"
      role="group"
      aria-labelledby={`${groupId}-label`}
    >
      {body}
    </div>
  );
}

function FeedbackButton({
  label,
  emoji,
  active,
  disabled,
  onPress,
}: {
  vote: SearchFeedbackVote;
  label: string;
  emoji: string;
  active: boolean;
  disabled: boolean;
  onPress: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      aria-pressed={active}
      aria-label={`${label} (${emoji})`}
      onClick={onPress}
      className={`min-h-11 rounded-lg border px-3 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600 disabled:opacity-50 ${
        active
          ? "border-slate-900 bg-slate-900 text-white"
          : "border-slate-300 bg-white text-slate-800 hover:bg-slate-100"
      }`}
    >
      <span aria-hidden="true">{emoji}</span> <span>{label}</span>
    </button>
  );
}
