import { PlainText } from "../../components/PlainText";
import {
  DREX_P_YES_THRESHOLD,
  formatStageChips,
} from "../../components/search/stageChips";
import type { Fragment } from "../../api/types";
import { answerSourceAnchorId } from "../answer/answerCitations";

export function ResultsList({
  fragments,
  emptyHint,
  citationAnchors = false,
  highlightedCitation = null,
}: {
  fragments: Fragment[];
  emptyHint?: string;
  citationAnchors?: boolean;
  highlightedCitation?: number | null;
}) {
  if (!fragments.length) {
    return (
      <p className="mt-4 text-sm text-slate-500">
        {emptyHint ??
          "Uruchom wyszukiwanie, aby zobaczyć fragmenty z pozycjami BM25 / kNN / RRF."}
      </p>
    );
  }
  return (
    <ol className="mt-4 space-y-4">
      {fragments.map((item) => (
        <li
          key={`${item.chunk_id}-${item.rank}`}
          id={citationAnchors ? answerSourceAnchorId(item.rank) : undefined}
          className={`scroll-mt-24 rounded-lg border p-3 ${
            highlightedCitation === item.rank
              ? "border-sky-300 bg-sky-50 ring-2 ring-sky-200"
              : "border-slate-100 bg-slate-50"
          }`}
        >
          <div className="flex flex-wrap items-baseline gap-2">
            <span className="text-sm font-semibold">
              {citationAnchors ? (
                <span className="font-mono text-sky-900">[{item.rank}]</span>
              ) : (
                `#${item.rank}`
              )}
            </span>
            <span className="text-sm text-slate-700">{item.source.label}</span>
            <span className="text-xs text-slate-500">
              score {item.score.toFixed(3)}
            </span>
          </div>
          <PlainText
            text={item.text}
            className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-800"
          />
          {item.stages ? (
            <ul
              className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600"
              aria-label={`Etapy rankingu dla wyniku #${item.rank}`}
            >
              {formatStageChips(item.stages).map((chip) => (
                <li key={chip} className="font-mono">
                  {chip}
                </li>
              ))}
              {item.stages.drex?.p_yes != null &&
              item.stages.drex.p_yes < DREX_P_YES_THRESHOLD ? (
                <li className="text-amber-800">
                  odpadł na Drex: P(tak) {item.stages.drex.p_yes.toFixed(2)}{" "}
                  &lt; {DREX_P_YES_THRESHOLD}
                </li>
              ) : null}
            </ul>
          ) : null}
        </li>
      ))}
    </ol>
  );
}
