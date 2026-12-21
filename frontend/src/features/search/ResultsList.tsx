import { useLayoutEffect, useRef, useState } from "react";
import { PlainText } from "../../components/PlainText";
import { StageBadges } from "../../components/search/StageBadges";
import { PersistentDetails } from "../../components/ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../../components/ui/detailsStorage";
import type { Fragment } from "../../api/types";
import { answerSourceAnchorId } from "../answer/answerCitations";

/** ~12 linii przy text-sm / leading-relaxed. */
const CLAMP_MAX_HEIGHT_CLASS = "max-h-[18rem]";

export function ResultsList({
  fragments,
  emptyHint,
  citationAnchors = false,
  highlightedCitation = null,
  heading = "Dokumenty",
  collapsibleSection = true,
  storageKeyPrefix = "search",
}: {
  fragments: Fragment[];
  emptyHint?: string;
  citationAnchors?: boolean;
  highlightedCitation?: number | null;
  heading?: string;
  /** Zwijana sekcja zewnętrzna (localStorage). */
  collapsibleSection?: boolean;
  storageKeyPrefix?: "search" | "answer";
}) {
  const body = !fragments.length ? (
    <p className="mt-2 text-sm text-slate-500">
      {emptyHint ??
        "Uruchom wyszukiwanie, aby zobaczyć fragmenty z pozycjami BM25 / kNN / RRF."}
    </p>
  ) : (
    <ol className="mt-2 space-y-2">
      {fragments.map((item) => {
        const summary = (
          <span className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-1">
            <span className="text-sm font-semibold">
              {citationAnchors ? (
                <span className="font-mono text-sky-900">[{item.rank}]</span>
              ) : (
                `#${item.rank}`
              )}
            </span>
            <span className="text-sm text-slate-700">
              {item.title}
              {item.page != null ? `, s. ${item.page}` : ""}
            </span>
            <span className="text-xs text-slate-500">
              score {item.score.toFixed(3)}
            </span>
            {item.stages ? (
              <StageBadges
                stages={item.stages}
                resultRank={item.rank}
                compact
              />
            ) : null}
          </span>
        );
        return (
          <li
            key={`${item.chunk_id}-${item.rank}`}
            id={citationAnchors ? answerSourceAnchorId(item.rank) : undefined}
            className={`scroll-mt-24 rounded-lg border ${
              highlightedCitation === item.rank
                ? "border-sky-300 bg-sky-50 ring-2 ring-sky-200"
                : "border-slate-100 bg-slate-50"
            }`}
          >
            <PersistentDetails
              storageKey={DETAILS_STORAGE_KEYS.resultDoc(
                storageKeyPrefix,
                item.doc_id || item.chunk_id,
              )}
              className="px-3 py-1"
              defaultOpen={highlightedCitation === item.rank}
              summary={summary}
            >
              <ClampedFragment text={item.text} />
            </PersistentDetails>
          </li>
        );
      })}
    </ol>
  );

  const headingNode = (
    <span className="font-medium text-slate-800">
      {heading}
      {fragments.length > 0 ? (
        <span className="ml-2 font-normal text-slate-500">
          ({fragments.length})
        </span>
      ) : null}
    </span>
  );

  if (!collapsibleSection) {
    return (
      <div className="mt-4">
        <h3 className="text-sm font-medium text-slate-800">{headingNode}</h3>
        {body}
      </div>
    );
  }

  return (
    <PersistentDetails
      storageKey={DETAILS_STORAGE_KEYS.resultsSection(storageKeyPrefix)}
      className="mt-4 rounded-lg border border-slate-100 bg-slate-50/50 px-3 py-1"
      defaultOpen
      summary={headingNode}
    >
      {body}
    </PersistentDetails>
  );
}

const CLAMP_LINES = 12;
const CLAMP_CHARS = 720;

function ClampedFragment({ text }: { text: string }) {
  const [expanded, setExpanded] = useState(false);
  const [overflows, setOverflows] = useState(false);
  const bodyRef = useRef<HTMLDivElement>(null);
  const likelyLong =
    text.split("\n").length > CLAMP_LINES || text.length > CLAMP_CHARS;

  useLayoutEffect(() => {
    const el = bodyRef.current;
    if (!el || expanded) return;
    setOverflows(el.scrollHeight > el.clientHeight + 1);
  }, [text, expanded]);

  const showToggle = expanded || overflows || likelyLong;

  return (
    <div className="pb-2">
      <div
        ref={bodyRef}
        className={`overflow-x-auto ${
          expanded ? "" : `${CLAMP_MAX_HEIGHT_CLASS} overflow-y-hidden`
        }`}
      >
        <PlainText
          text={text}
          className="min-w-0 whitespace-pre-wrap text-sm leading-relaxed text-slate-800"
        />
      </div>
      {showToggle ? (
        <button
          type="button"
          className="mt-1 min-h-11 rounded-lg px-2 text-sm font-medium text-slate-800 underline-offset-2 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
          aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? "Zwiń" : "Pokaż całość"}
        </button>
      ) : null}
    </div>
  );
}
