import type { Fragment } from "../../api/types";
import { PersistentDetails } from "../../components/ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../../components/ui/detailsStorage";
import { GoldenPlaygroundDraftPanel } from "../golden/GoldenPlaygroundDraftPanel";
import { SearchFeedback } from "./SearchFeedback";
import type { SearchFeedbackVote } from "./searchFeedbackStorage";

export function SearchEvaluationPanel({
  traceId,
  query,
  queryClass,
  fragments,
  vote,
  onVote,
  disabled,
  storageKey = DETAILS_STORAGE_KEYS.searchFeedback,
  source = "search",
  referenceAnswerHint,
  showVotes = true,
}: {
  traceId: string;
  query: string;
  queryClass: string;
  fragments: Fragment[];
  vote: SearchFeedbackVote | null;
  onVote?: (vote: SearchFeedbackVote) => void;
  disabled?: boolean;
  storageKey?: string;
  source?: "search" | "answer";
  referenceAnswerHint?: string;
  showVotes?: boolean;
}) {
  const voteButtons =
    showVotes && onVote ? (
      <span className="ml-auto flex shrink-0 gap-1">
        <HeaderVoteButton
          emoji="👍"
          label="Przydatne"
          active={vote === "up"}
          disabled={Boolean(disabled)}
          onPress={() => onVote("up")}
        />
        <HeaderVoteButton
          emoji="👎"
          label="Nieprzydatne"
          active={vote === "down"}
          disabled={Boolean(disabled)}
          onPress={() => onVote("down")}
        />
      </span>
    ) : null;

  return (
    <PersistentDetails
      storageKey={storageKey}
      className="mt-4 rounded-lg border border-slate-100 bg-slate-50 px-3 py-1"
      summary={
        <span className="flex w-full min-w-0 flex-wrap items-center gap-2">
          <span className="font-medium text-slate-800">
            Ocena wyników / Dodaj do golden setu
          </span>
          {voteButtons}
        </span>
      }
    >
      {showVotes && onVote ? (
        <SearchFeedback
          traceId={traceId}
          vote={vote}
          disabled={Boolean(disabled)}
          onVote={onVote}
          embed
        />
      ) : null}
      {fragments.length > 0 && query.trim() ? (
        <GoldenPlaygroundDraftPanel
          traceId={traceId}
          query={query}
          queryClass={queryClass}
          fragments={fragments}
          source={source}
          feedbackVote={vote}
          referenceAnswerHint={referenceAnswerHint}
          disabled={disabled}
        />
      ) : null}
    </PersistentDetails>
  );
}

function HeaderVoteButton({
  emoji,
  label,
  active,
  disabled,
  onPress,
}: {
  emoji: string;
  label: string;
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
      className={`inline-flex min-h-11 min-w-11 items-center justify-center rounded-lg border text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600 disabled:opacity-50 ${
        active
          ? "border-slate-900 bg-slate-900 text-white"
          : "border-slate-300 bg-white text-slate-800 hover:bg-slate-100"
      }`}
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        onPress();
      }}
    >
      <span aria-hidden="true">{emoji}</span>
    </button>
  );
}
